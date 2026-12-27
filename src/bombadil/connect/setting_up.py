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
from dataclasses import dataclass

from ..notices import one_line
from . import calendar_setup, cardmake, manifest, slack_setup
from .protocol import CALENDAR, valid_connection_id, web_url

SERVICES = ("slack", "linear", "notion", "jira", "todoist", "clickup", "google-calendar", "outlook-calendar")
KEYS = ("app_token", "user_token", "link")
# What the person's words must have said one of, for a service to be started.
NAMED = {
    "slack": ("slack",),
    "linear": ("linear",),
    "notion": ("notion",),
    "jira": ("jira", "atlassian"),
    "todoist": ("todoist",),
    "clickup": ("clickup",),
    "google-calendar": ("calendar", "calendars", "googlecalendar", "meetings"),
    "outlook-calendar": ("calendar", "calendars", "outlook", "outlookcalendar", "meetings"),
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
NOT_STARTED = "Call connect_start for it first."
SIGN_IN = ("Signing in is the only thing the user does: at a sign-in, a code or a puzzle call browser_hand_over, then "
           "browser_wait, then connect_start again, which opens this page again.")
SLACK_STEPS = ("Set Slack up yourself in the panel. Pick the workspace if it asks, then Next and Create. If the list "
               "already has an app called Bombadil, close the dialog and open that one instead of making a second. On "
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
                  "then call this again. If the calendar has none, say so and stop."}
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
                    session: str | None = None) -> tuple[bool, str]:
        if service not in SERVICES:
            return False, f"service is one of {', '.join(SERVICES)}."
        name = title(service)
        if not self.hands.named(turn, *NAMED[service]):
            return False, NOT_ASKED.format(name=name)
        if service == "slack":
            return await self._slack(turn, typed, alive, session)
        if service.endswith("-calendar"):
            return await self._calendar(turn, service, typed, alive, session)
        return await self._tool(turn, service, typed, alive, session)

    async def key(self, turn: int, name, typed: str = "", alive: Callable[[], bool] = lambda: True,
                  session: str | None = None) -> tuple[bool, str]:
        if name not in KEYS:
            return False, f"name is one of {', '.join(KEYS)}."
        going = self._going.get(CALENDAR if name == "link" else "slack")
        if going is None or going.turn != turn:
            return False, NOT_STARTED
        if name == "link":
            return await self._link(turn, going, typed, alive, session)
        return await self._token(turn, going, name, typed, alive, session)

    # -- the services --

    async def _slack(self, turn, typed, alive, session) -> tuple[bool, str]:
        self.says.hand_over("slack")
        cid, _begun = await self.says.place("slack")
        if not cid:
            return False, STUCK.format(name="Slack")
        row = await self._row(cid)
        if row.get("state") == "ok":
            return True, "Slack is already connected."
        held = slack_setup.held_tokens(row)
        before = self._going.get("slack")
        app = before.app if before is not None and before.cid == cid else ""
        self._going["slack"] = _Going(turn, cid, app=app)
        steps = SLACK_STEPS
        if held:
            steps = SLACK_MADE + " ".join(SLACK_REST[n] for n in ("app_token", "user_token") if n not in held)
        url = manifest.apps_url() if held else manifest.creation_url()
        return await self._open(turn, "slack", url, steps, typed, alive, session)

    async def _tool(self, turn, service, typed, alive, session) -> tuple[bool, str]:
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
        cid, _begun = await self.says.place(CALENDAR)
        if not valid_connection_id(cid):
            return False, STUCK.format(name="Your calendar")
        self._going[CALENDAR] = _Going(turn, cid, provider=provider)
        if provider == "google":
            return await self._open(turn, service, calendar_setup.PROVIDERS["google"].pages + "r/settings",
                                    GOOGLE_STEPS, typed, alive, session)
        return await self._open(turn, service, await self._outlook(), OUTLOOK_STEPS, typed, alive, session)

    async def _outlook(self) -> str:
        """The settings page on the Outlook that is open in the browser already, else a work account's."""
        pages = calendar_setup.PROVIDERS["outlook"].pages
        try:
            tabs = (await self.hands.ask("tabs", ASK_S) or {}).get("tabs") or []
        except Exception:  # noqa: BLE001 - no browser yet: opening starts it
            tabs = []
        hosts = [calendar_setup._host(t.get("url")) for t in tabs if isinstance(t, dict)]
        base = next((pages[h] for h in hosts if h in pages), pages["outlook.office.com"])
        return base + "options/calendar/SharedCalendars"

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
        return True, await self._after_token(going.cid)

    async def _after_token(self, cid: str) -> str:
        until = self.clock() + CONNECT_WAIT_S
        while True:
            row = await self._row(cid)
            state = row.get("state")
            if state == "ok":
                name = one_line(row.get("name"), 60)
                return f"Stored. Slack is connected to “{name}”." if name else "Stored. Slack is connected."
            if state == "blocked":
                return f"Stored. {SAY_WALL}"
            held = slack_setup.held_tokens(row)
            if len(held) < 2 and state != "error":
                missing = [n for n in ("app_token", "user_token") if n not in held]
                if len(missing) < 2:
                    return f"Stored. {SLACK_REST[missing[0]]}"
            if state == "error":
                note = one_line(row.get("note"), 160)
                return f"Stored, but Slack would not take the connection: “{note}”" if note \
                    else "Stored, but Slack would not take the connection."
            if self.clock() >= until:
                return "Stored. Slack has not answered yet: check with connections in a moment."
            await asyncio.sleep(POLL_S)

    async def _link(self, turn, going, typed, alive, session) -> tuple[bool, str]:
        cls = calendar_setup.PROVIDERS[going.provider]
        ok, text, got = await self.hands.take_key(turn, cls.link, {"connection": going.cid, "name": "link"},
                                                  cls.site + cls.settings, typed, alive, session)
        if not ok:
            return False, text
        why = str(got.get("why") or "")
        if got.get("stored") is not True:
            if why in (calendar_setup.ALREADY, calendar_setup.AGAIN):
                return True, f"{why} Choose another one on that page if they wanted a different one."
            return False, one_line(why, 300) if got.get("found") and why else NO_KEY["link"]
        return True, await self._read(going)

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

    async def _row(self, cid: str) -> dict:
        got = await self.request("connections", ASK_S)
        rows = got.get("connections") if isinstance(got, dict) else None
        return next((r for r in rows or [] if isinstance(r, dict) and r.get("id") == cid), {})
