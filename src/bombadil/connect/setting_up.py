"""Setting a connection up by itself: what the agent's `connect_start` and `connect_key` do
(docs/design/setting-up.md).

`connect_start` opens the service's page in the panel, takes over a walk that was pointing the person through it, and
lets the hands press what `[[setup]]` of leaving.toml names for that service until the turn ends. `connect_key` takes
a token, or a calendar's private link, off the page the hands are on and into the connection service. The person signs
in and nothing else.

Why it is shaped this way:

- Only a service the person named in this conversation can be started: they typed it, or pressed a button that says it.
  A page or a message cannot name one (their words are not the person's).
- A key is never here and never in front of the model: the browser service reads it off the page and hands it to the
  connection service, and the pattern and the addresses it is taken from are these, not the model's.
- The steps are told in the answer, not held by a script: the pages change, and the model reads what is there. The
  walks (slack_setup.py, calendar_setup.py) stay for a machine with no AI.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from ..notices import one_line
from . import calendar_setup, cardmake, manifest, slack_setup
from .client import ConnectError
from .protocol import CALENDAR, valid_connection_id, web_url

SERVICES = ("slack", "linear", "notion", "jira", "todoist", "clickup", "google-calendar", "outlook-calendar")
KEYS = ("app_token", "user_token", "link", "page")     # "page": a calendar that hides its link
BROKEN = ("error", "blocked")                             # a connection that stands and does not work
# What the person's words must have said one of, for a service to be started.
NAMED = {
    "slack": ("slack",),
    "linear": ("linear",),
    "notion": ("notion",),
    "jira": ("jira", "atlassian"),
    "todoist": ("todoist",),
    "clickup": ("clickup",),
    "google-calendar": ("calendar", "calendars", "googlecalendar"),
    "outlook-calendar": ("calendar", "calendars", "outlook", "outlookcalendar"),
}
TITLES = {"google-calendar": "Google Calendar", "outlook-calendar": "Outlook calendar"}

ADD_S = 20.0             # one `add_connection`
ASK_S = 6.0              # one `connections`
CONNECT_WAIT_S = 15.0    # after the last key: how long the service is given to say it works
READ_WAIT_S = 40.0       # and a calendar's first read
POLL_S = 1.0

NOT_ASKED = ("The user has not asked to connect {name} in this conversation. Ask them whether they want it, and have "
             "them say: connect {name}.")
STUCK = "{name} would not start just now. Try again in a moment."
ALREADY_SLACK = ("Slack is already connected{to}. Say so and stop. Only if the user asked for another workspace, call "
                 "connect_start for slack again with another true.")
LINK_FIRST = "Look for the link first: call connect_key with name link while the calendar's settings are shown."
NOT_THEIR_TURN = ("The user did not ask for this turn, so nothing is set up in it. Leave it, and tell them what to type: "
                  "connect, and the name of what they want.")
NOT_STARTED = "Call connect_start for it first."
SIGN_IN = ("Signing in is the only thing the user does: at a sign-in, a code or a puzzle call browser_hand_over, then "
           "browser_wait, then connect_start again, which opens this page again.")
SLACK_STEPS = ("Set Slack up yourself in the panel. Pick the workspace if it asks, then Next and Create. {app} On "
               "the app's page, under App-Level Tokens press Generate Token and Scopes, name it Bombadil, Add Scope "
               "connections:write and press Generate, then call connect_key with name app_token and press Done. Then "
               "Install App in the menu, Install to Workspace and Allow, and call connect_key with name user_token on "
               "that page. Never press Delete App, Regenerate, Revoke or Copy. If an administrator has to approve the "
               "app, stop and say so.")
SLACK_REST = {"app_token": "Still to do: under App-Level Tokens press Generate Token and Scopes, name it Bombadil, add "
                           "connections:write, Generate, then connect_key with name app_token.",
              "user_token": "Still to do: Install App in the menu, Install to Workspace and Allow, then connect_key "
                            "with name user_token on that page."}
SLACK_MADE = "The app is made already: open the one called Bombadil in the list. "
# Each workspace has an app of its own, and the list of apps shows those of every workspace signed in to.
SLACK_ONE = ("If the list already has an app called Bombadil, close the dialog and open that one instead of making a "
             "second.")
SLACK_OWN = ("{others} is connected with an app of its own, which is not this one: pick the workspace being set up, and "
             "open a Bombadil app in the list only if the list shows it in that workspace.")
SLACK_MADE_OWN = ("The app is made already: open the Bombadil that the list shows in the workspace being set up, not the "
                  "one of {others}. ")
# (They may have deleted it, which is how a key that was seen is cancelled.)
SLACK_GONE = "If the list shows none for this workspace, it was deleted: call connect_start for slack again with gone true. "
SLACK_SAME = ("Stored, but these keys are for “{name}”, which another connection holds already. Tell the user that, and "
              "do not say another workspace was connected.")
TOOL_STEPS = ("Let Bombadil in on {name}'s page yourself: choose the workspace or site if it asks, then Allow, "
              "Authorize or Accept. Then check with connections.")
GOOGLE_STEPS = ("Set it up yourself: under Settings for my calendars choose their main calendar (or the one they "
                "named), press Integrate calendar, and if Secret address in iCal format is covered press the eye "
                "beside it. Then call connect_key with name link. You never see the address, and never press Copy or "
                "Reset.")
OUTLOOK_STEPS = ("Publish it yourself: under Publish a calendar choose their main calendar (or the one they named) and "
                 "Can view all details, press Publish, then call connect_key with name link. You never see the link, "
                 "and never press Unpublish or Reset.")
NO_KEY = {"app_token": "No app-level token shows on this page. Open the app's Basic Information, generate one with "
                       "connections:write (or open the one there is) and call this again while it is shown.",
          "user_token": "No user token shows on this page. Open OAuth & Permissions (after installing the app) and "
                        "call this again.",
          "link": "No private link shows on this page. Show the Secret address (Google) or press Publish (Outlook), "
                  "then call this again. If the calendar hides its link (a work account can), call connect_key with "
                  "name page: “today” then leads to the calendar's own page."}
SAY_WALL = slack_setup.SAY_WALL


def title(service: str) -> str:
    return TITLES.get(service) or cardmake.service_title(service)


@dataclass
class _Going:
    """What the running turn is setting up."""

    turn: int
    cid: str
    provider: str = ""     # google or outlook, for a calendar
    app: str = ""          # the Slack app the first token came from: the second comes from the same
    redo: bool = False     # a Slack connection that stopped working is given new keys, both of them
    stored: set[str] = field(default_factory=set)      # ... the ones given so far
    made: bool = False     # a calendar connection that this setup made, and has put nothing in
    looked: bool = False   # its link was looked for and not found
    base: str = ""         # the calendar's own address, for its day page


class Setups:
    """`hands` is the browser broker (browserd/tools.py), `says` agentd's connect_watch.Says, `request(op, timeout,
    **args)` reaches the connection service and `agenda` is agentd's calendar, when it has one."""

    def __init__(self, hands, says, request: Callable, agenda=None, clock: Callable[[], float] = time.monotonic):
        self.hands = hands
        self.says = says
        self.request = request
        self.agenda = agenda
        self.clock = clock
        self._going: dict[str, _Going] = {}     # "slack" or "calendar"

    def end(self, turn: int) -> None:
        """The turn is over: what it was setting up is no longer anybody's (a connection stays, for the next one)."""
        for key, going in list(self._going.items()):
            if going.turn == turn:
                del self._going[key]
                if key == CALENDAR:
                    self.says.quiet.discard(going.cid)

    async def start(self, turn: int, service, typed: str = "", alive: Callable[[], bool] = lambda: True,
                    session: str | None = None, another: bool = False, gone: bool = False) -> tuple[bool, str]:
        if service not in SERVICES:
            return False, f"service is one of {', '.join(SERVICES)}."
        name = title(service)
        if not self.hands.named(turn, *NAMED[service]):
            return False, NOT_ASKED.format(name=name)
        if service == "slack":
            return await self._slack(turn, typed, alive, session, another, gone)
        if service.endswith("-calendar"):
            return await self._calendar(turn, service, typed, alive, session)
        return await self._tool(turn, service, typed, alive, session)

    async def key(self, turn: int, name, typed: str = "", alive: Callable[[], bool] = lambda: True,
                  session: str | None = None) -> tuple[bool, str]:
        if name not in KEYS:
            return False, f"name is one of {', '.join(KEYS)}."
        going = self._going.get(CALENDAR if name in ("link", "page") else "slack")
        if going is None or going.turn != turn:
            return False, NOT_STARTED
        if name == "link":
            return await self._link(turn, going, typed, alive, session)
        if name == "page":
            return await self._page(going)
        return await self._token(turn, going, name, typed, alive, session)

    # -- the services --

    async def _slack(self, turn, typed, alive, session, another, gone) -> tuple[bool, str]:
        """One workspace is one connection: one that works is left as it is unless another was asked for, one that
        stopped working is given new keys, and one that was begun is finished. `gone`: the app that was made for it is
        no longer there, so it is made again."""
        self.says.hand_over("slack")
        rows = [r for r in await self._rows() if r.get("service") == "slack"]
        before = self._going.get("slack")
        mine = next((r for r in rows if before is not None and before.turn == turn and r.get("id") == before.cid), None)
        if another and mine is not None and mine.get("state") == "ok":
            mine = None             # (the one begun in this turn is done, and another is asked for)
        if mine is None and not another:
            # One that stopped working comes first: another that works does not make it work.
            mine = next((r for r in rows if r.get("state") in BROKEN and valid_connection_id(r.get("id"))), None)
            working = next((r for r in rows if r.get("state") == "ok"), None)
            if mine is None and working is not None:
                name = one_line(working.get("name"), 60)
                return True, ALREADY_SLACK.format(to=f" to “{name}”" if name else "")
        if mine is not None and mine.get("state") == "ok":
            return True, "Slack is already connected."
        if mine is None:
            cid, _begun = await self.says.place("slack")
            if not cid:
                return False, STUCK.format(name="Slack")
            row = await self._row(cid)
        else:
            cid, row = mine["id"], mine
        same = before if before is not None and before.cid == cid else None
        broken = row.get("state") in BROKEN
        redo = broken or gone or (same is not None and same.redo)
        stored = set(same.stored) if same else set()
        if gone or (broken and len(stored) >= 2):
            stored = set()          # (their app is gone, or Slack would not take the two: both are taken again)
        # What a broken connection holds is what does not work: only what was taken since counts.
        held = sorted(stored) if redo else slack_setup.held_tokens(row)
        self._going["slack"] = _Going(turn, cid, app=same.app if same and not gone else "", redo=redo, stored=stored)
        names = (one_line(r.get("name"), 60) for r in rows
                 if r.get("id") != cid and r.get("state") in ("ok", *BROKEN))
        # (A connection that was never named after its workspace still says "Slack".)
        others = " and ".join(f"“{n}”" for n in dict.fromkeys(names) if n and n != title("slack"))
        steps = SLACK_STEPS.format(app=SLACK_OWN.format(others=others) if others else SLACK_ONE)
        if held:
            made = SLACK_MADE_OWN.format(others=others) if others else SLACK_MADE
            steps = made + SLACK_GONE + " ".join(SLACK_REST[n] for n in ("app_token", "user_token") if n not in held)
        name = one_line(row.get("name"), 60)
        if redo and name and name != title("slack"):
            steps = f"These are new keys for the workspace “{name}”: pick that one. {steps}"
        url = manifest.apps_url() if held else manifest.creation_url()
        return await self._open(turn, "slack", url, steps, typed, alive, session)

    async def _tool(self, turn, service, typed, alive, session) -> tuple[bool, str]:
        conn = await self.request("add_connection", ADD_S, service=service)
        conn = conn if isinstance(conn, dict) else {}
        if conn.get("state") in BROKEN and not web_url(conn.get("open")) and valid_connection_id(conn.get("id")):
            # A sign-in that failed or ran out is not started again by itself: the connection is made afresh.
            await self.request("remove_connection", ADD_S, id=conn["id"])
            conn = await self.request("add_connection", ADD_S, service=service)
            conn = conn if isinstance(conn, dict) else {}
        name = title(service)
        if conn.get("state") == "ok":
            return True, f"{name} is already connected."
        url = web_url(conn.get("open"))
        if not url:
            return False, one_line(conn.get("note"), 160) or STUCK.format(name=name)
        return await self._open(turn, service, url, TOOL_STEPS.format(name=name), typed, alive, session)

    async def _calendar(self, turn, service, typed, alive, session) -> tuple[bool, str]:
        provider = service.partition("-")[0]
        self.says.quiet.discard(self.says.hand_over(CALENDAR))
        before = self._going.get(CALENDAR)
        if before is not None:
            self.says.quiet.discard(before.cid)     # so that `place` picks its own unfinished one up again
        cid, begun = await self.says.place(CALENDAR)
        if not valid_connection_id(cid):
            return False, STUCK.format(name="Your calendar")
        made = before.made if before is not None and before.cid == cid else not begun
        base = calendar_setup.PROVIDERS["google"].pages if provider == "google" else await self._outlook()
        self._going[CALENDAR] = _Going(turn, cid, provider=provider, made=made, base=base)
        if provider == "google":
            return await self._open(turn, service, base + "r/settings", GOOGLE_STEPS, typed, alive, session)
        return await self._open(turn, service, base + "options/calendar/SharedCalendars", OUTLOOK_STEPS, typed, alive,
                                session)

    async def _outlook(self) -> str:
        """The address of the Outlook that is open in the browser already, else a work account's."""
        pages = calendar_setup.PROVIDERS["outlook"].pages
        try:
            tabs = (await self.hands.ask("tabs", ASK_S) or {}).get("tabs") or []
        except Exception:  # noqa: BLE001 - no browser yet: opening starts it
            tabs = []
        hosts = [calendar_setup._host(t.get("url")) for t in tabs if isinstance(t, dict)]
        return next((pages[h] for h in hosts if h in pages), pages["outlook.office.com"])

    async def _open(self, turn, service, url, steps, typed, alive, session) -> tuple[bool, str]:
        ok, text = await self.hands.set_up(turn, service, url, typed, alive, session)
        if not ok:
            return False, text
        return True, f"{steps} {SIGN_IN}\n\n{text}"

    # -- the keys --

    async def _token(self, turn, going, name, typed, alive, session) -> tuple[bool, str]:
        prefix = manifest.APP_TOKEN_PREFIX if name == "app_token" else manifest.USER_TOKEN_PREFIX
        # Only off a page of an app's own settings, and of the one app both keys come from.
        where = r"^https://(?:api|app)\.slack\.com" + (slack_setup.app_page(going.app) if going.app
                                                        else slack_setup.APP_PAGE + r"(?:[/?#]|$)")
        ok, text, got = await self.hands.take_key(turn, slack_setup.token_pattern(prefix),
                                                  {"connection": going.cid, "name": name}, where, typed, alive, session)
        if not ok:
            return False, text
        if got.get("stored") is not True:
            why = got.get("why") if got.get("found") else NO_KEY[name]
            return False, one_line(why, 300) or NO_KEY[name]
        found = slack_setup.APP_ID.search(str(got.get("url") or "").partition("?")[0])
        going.app = found.group(1) if found else going.app
        going.stored.add(name)
        return True, await self._after_token(going)

    async def _after_token(self, going) -> str:
        if going.redo and len(going.stored) < 2:     # the other key is as old as the one that was replaced
            return f"Stored. {SLACK_REST[next(n for n in ('app_token', 'user_token') if n not in going.stored)]}"
        until = self.clock() + CONNECT_WAIT_S
        while True:
            row = await self._row(going.cid)
            state = row.get("state")
            if state == "ok":
                name = one_line(row.get("name"), 60)
                if name and name != title("slack") and any(
                        r.get("id") != going.cid and r.get("service") == "slack" and r.get("state") == "ok"
                        and one_line(r.get("name"), 60) == name for r in await self._rows()):
                    return SLACK_SAME.format(name=name)
                return f"Stored. Slack is connected to “{name}”." if name else "Stored. Slack is connected."
            if state == "blocked":
                return f"Stored. {SAY_WALL}"
            held = slack_setup.held_tokens(row)
            if len(held) < 2 and state != "error":
                missing = [n for n in ("app_token", "user_token") if n not in held]
                if len(missing) < 2:
                    return f"Stored. {SLACK_REST[missing[0]]}"
            if state == "error" and (not going.redo or self.clock() >= until):     # (an old error takes a moment to go)
                note = one_line(row.get("note"), 160)
                return f"Stored, but Slack would not take the connection: “{note}”" if note \
                    else "Stored, but Slack would not take the connection."
            if self.clock() >= until:
                return "Stored. Slack has not answered yet: check with connections in a moment."
            await asyncio.sleep(POLL_S)

    async def _link(self, turn, going, typed, alive, session) -> tuple[bool, str]:
        if not await self._place_again(going):
            return False, STUCK.format(name="Your calendar")
        cls = calendar_setup.PROVIDERS[going.provider]
        ok, text, got = await self.hands.take_key(turn, cls.link, {"connection": going.cid, "name": "link"},
                                                  cls.site + cls.settings, typed, alive, session)
        if not ok:
            return False, text
        why = str(got.get("why") or "")
        if got.get("stored") is not True:
            if why in (calendar_setup.ALREADY, calendar_setup.AGAIN):
                await self._drop_unused(going)
                return True, f"{why} Choose another one on that page if they wanted a different one."
            if got.get("found") and why:
                return False, one_line(why, 300)
            going.looked = True
            return False, NO_KEY["link"]
        going.made = False
        said = await self._read(going)
        if going.provider == "outlook":      # Publish made a link that did not exist, and the person is told
            said += " I published it: anyone who has the private link can read it."
        return True, said

    async def _page(self, going) -> tuple[bool, str]:
        """A calendar that hides its link: what is kept is its own page of today, as the walk keeps it
        (calendar_setup.py). The address is ours, and only once the link was looked for."""
        if not going.looked:
            return False, LINK_FIRST
        if not await self._place_again(going):
            return False, STUCK.format(name="Your calendar")
        cls = calendar_setup.PROVIDERS[going.provider]
        day = going.base + ("r/day" if going.provider == "google" else "view/day")
        try:
            await self.request("store_secret", ADD_S, connection=going.cid, name="page", value=day)
        except ConnectError as e:
            if str(e) != calendar_setup.ALREADY:
                return False, one_line(str(e), 300)
            await self._drop_unused(going)
            said = cls.say_held
        else:
            said = cls.say_hidden
        self.says.quiet.discard(going.cid)
        self._going.pop(CALENDAR, None)
        return True, said

    async def _place_again(self, going) -> bool:
        """A calendar connection to put something in: a duplicate's was taken away again."""
        if going.cid:
            return True
        cid, begun = await self.says.place(CALENDAR)
        if not valid_connection_id(cid):
            return False
        going.cid, going.made = cid, not begun
        return True

    async def _drop_unused(self, going) -> None:
        """A calendar connection that this setup made and that nothing can go in is not left behind."""
        if going.made and going.cid:
            self.says.quiet.discard(going.cid)
            await self.request("remove_connection", ADD_S, id=going.cid)
            going.cid, going.made = "", False

    async def _read(self, going) -> str:
        """The link is stored: wait for the calendar to be read once, and say what came of it."""
        until = self.clock() + READ_WAIT_S
        while True:
            row = await self._row(going.cid)
            state = row.get("state")
            if state == "ok":
                self.says.quiet.discard(going.cid)
                self._going.pop(CALENDAR, None)
                if self.agenda is not None:
                    await self.agenda.took_place_of(going.cid)
                name = one_line(row.get("name"), 60)
                return f"Your calendar “{name}” is connected." if name else "Your calendar is connected."
            if state in ("error", "blocked"):
                note = one_line(row.get("note"), 160)
                return f"The link is stored, but the calendar could not be read: “{note}”" if note \
                    else "The link is stored, but the calendar could not be read."
            if self.clock() >= until:
                return "The link is stored, and the calendar has not been read yet: check with connections in a moment."
            await asyncio.sleep(POLL_S)

    async def _rows(self) -> list[dict]:
        got = await self.request("connections", ASK_S)
        rows = got.get("connections") if isinstance(got, dict) else None
        return [r for r in rows or [] if isinstance(r, dict)]

    async def _row(self, cid: str) -> dict:
        return next((r for r in await self._rows() if r.get("id") == cid), {})
