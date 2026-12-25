"""Connecting a calendar: the walk through Google's or Outlook's settings to its private link, and the private link a
person copied or typed (docs/CALENDAR.md, "The connection").

`run_setup` is the Slack recipe (slack_setup.py) on other pages, and keeps its rules: the person presses everything,
the first page is all it opens, the link goes from the page to the connection service through the browser service's
`take` and is never seen here, and whatever happens ends in a sentence. The steps:

- Google: its settings open, the person chooses a calendar on the left, and the pointer is on Integrate calendar until
  the secret address is on the page. It may be shown as dots until the eye beside it is pressed: then the pointer is
  on the eye.
- Outlook: its page of shared calendars opens, the person chooses the calendar and what the link may show, and presses
  Publish. That makes the link, which is a change to their account, so it is said before they press.
- An administrator can hide the link: Google then shows a calendar's public address and no secret one, Outlook shows
  sharing and no Publish. That is only believed of a page that has stayed like it for a few seconds, since a page
  that is still being drawn looks the same. Google shows the same of a calendar that is somebody else's, so there it
  is said first, and the person has time to choose another one. The connection is then given the address of the
  calendar's own page instead, which is one written here and nothing the page said. That address is the same for every
  calendar of a service, so a second one that hides its link adds nothing, and its connection is not wanted.

NOTHING HERE WAS CHECKED AGAINST GOOGLE'S OR MICROSOFT'S REAL PAGES. The words on the buttons, the addresses of the
settings pages and what a page without a link looks like are from memory of them, in English, and are tested against
imitations (tests/browserd_fakes/calendar_pages.py). The link itself is found by its shape, whatever the page's
language. Where the words are not found, the recipe says what it is looking for and keeps waiting. The shapes of the
other services' links, and which part of each is the key, are from memory too.

A private link that comes another way passes through here as text: `clean_link` says whether what was copied is one,
`private_link` finds one in what was typed into the pill (from where it must not go on), `read_clipboard` reads what
was copied. None of them logs it, repeats it or puts it in an exception.
"""

import os
import re
import select
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import ClassVar
from urllib.parse import unquote, urlsplit

from .. import plaintext
from ..browserd import client as browserd_client
from . import client as connect_client
from . import protocol
from .slack_setup import (
    CALL_S,
    HINT_AFTER_S,
    OPEN_S,
    PAUSE_S,
    SAY_STOPPED,
    STORE_GRACE_S,
    _NotReady,
    _NotThere,
    _sentence,
    _Setup,
    _Stop,
)

LINK_WAIT_S = 780.0        # the person signs in, looks for the calendar, reads; with what is around it, less than the
                           # 15 minutes agentd gives a walk (watch.SETUP_SECONDS), so it can say itself why it ended
CONNECTION_WAIT_S = 45.0   # the first look at the calendar: the service gives the file 30 seconds, and then reads it
SHOW_AFTER_S = 1.5         # the words beside the link are there and the link is not, for this long: it is covered
HIDDEN_AFTER_S = 4.0       # what stands beside the link is there and its words are not, for this long: it is hidden
UNSHOWN_AFTER_S = 2.0      # the same of one of Google's calendars, which may not be the person's own: it is said ...
UNCHOSEN_AFTER_S = 20.0    # ... and believed when no other one was chosen for this long
BARE_AFTER_S = 20.0        # one of Outlook's that has nothing beside it either is believed after this long
ASK_S = 5.0                # one call to the connection service
ROW_PX = 60.0

SECRET_WORDS = "Secret address in iCal format"
PUBLIC_WORDS = "Public address in iCal format"
# The connection service's sentences for a link it has, of a calendar that works and of one that does not. The first is
# not the end of a walk: there may be another one.
ALREADY = "That calendar is already connected."
AGAIN = "That calendar is here already. I'll look at it again."

SAY_GOOGLE = ("Google Calendar's settings are opening. Sign in if Google asks. Then, under Settings for my calendars, "
              "choose the calendar to connect.")
SAY_INTEGRATE = "Now press Integrate calendar. The secret address is there."
SAY_SHOW = f"The secret address is covered. Press the eye beside {SECRET_WORDS} to show it."
SAY_GOOGLE_ALREADY = f"{ALREADY} Choose another one under Settings for my calendars."
SAY_GOOGLE_UNSHOWN = "This calendar shows no private link. Choose another one, or wait and I will keep its own page."
SAY_GOOGLE_HIDDEN = ("This calendar hides its private link, so “today” leads to Google Calendar's own page. "
                     "Say connect calendar to choose another one.")
SAY_GOOGLE_HELD = ("This calendar hides its private link. Google Calendar's own page is connected already, "
                   "so there is nothing to add.")
SAY_OUTLOOK = ("Publish makes a private link in your Outlook account, which changes it. Under Publish a calendar, "
               "choose yours and Can view all details, then press Publish.")
SAY_OUTLOOK_ALREADY = "The calendar published there is already connected. Choose another one and press Publish."
SAY_OUTLOOK_HIDDEN = "This calendar hides its private link, so “today” leads to Outlook's own page."
SAY_OUTLOOK_HELD = ("This calendar hides its private link. Outlook's own page is connected already, "
                    "so there is nothing to add.")
SAY_TAKEN = "I have the private link. Looking at that calendar."
SAY_UNREAD = "The private link is stored, but the calendar has not been read yet. Look in Connected here in a moment."
SAY_GAVE_UP = "I did not see the calendar's private link, so I stopped. Say connect calendar to try again."


@dataclass(frozen=True)
class Step:
    """What a look at the settings page came to: what to point at, what to say when it starts and what to say when there
    is nothing to point at, once the page was like it for `after` seconds. The link is hidden once the page was like it
    for `hidden` seconds; 0 is a page that does not say so, however long it stays."""

    name: str
    pointers: tuple = ()
    say: str = ""
    hint: str = ""
    after: float = 0.0
    hidden: float = 0.0


AWAY = Step("away")        # a sign-in, or a page that is still being drawn: nothing to say about it


class _CalendarSetup(_Setup):
    """`_Setup` has the calls that can be called off and the pointer. The walk, and how it ends, are this one's."""

    site = settings = ""       # patterns: an address of the service's, and what follows it on its settings page
    # The link as the service writes it. The browser service runs this over whatever a page holds, so it takes no
    # longer than the text is long: every part is bounded and ends at a character that cannot be in it.
    link = ""
    say_open = say_hidden = say_held = hint_open = ""
    lists = False              # its page has the links of several calendars, so one found there may not be the one meant

    def __init__(self, connection_id, say, cancelled, browserd, connect):
        super().__init__(connection_id, say, cancelled, browserd, connect)
        self.refused = False                       # the link on this page is one that is connected already
        self.needless = False                      # nothing was given to the connection, and it is not to be kept
        self._was: tuple[str, str] = ("", "")      # the connection's state and note before anything was stored

    def address(self) -> str:
        """The settings page to open."""
        raise NotImplementedError

    def day(self) -> str:
        """The page of today, for a calendar that hides its link."""
        raise NotImplementedError

    def step(self, text: str) -> Step:
        """What to do on the settings page, by its text (small letters, one space between words)."""
        raise NotImplementedError

    # -- the walk --

    def go(self) -> dict:
        if not (isinstance(self.cid, str) and protocol.valid_connection_id(self.cid)
                and self.cid.startswith(f"{protocol.CALENDAR}:")):
            raise _Stop(False, "That is not a calendar connection.")
        self._was = self._state(self._connection())
        self._call("open", OPEN_S, url=self.address())
        self._say(self.say_open)
        if self._found():
            return self._finish()
        try:
            self._ask("store_secret", STORE_GRACE_S, connection=self.cid, name="page", value=self.day())
        except _Stop as stop:
            if stop.sentence != ALREADY:
                raise
            self.needless = True
            return {"ok": True, "say": self.say_held}
        return {"ok": True, "say": self.say_hidden}

    def _found(self) -> bool:
        """Wait for the link and take it, pointing at what the person is to press. False when the page hides it."""
        deadline = time.monotonic() + LINK_WAIT_S
        at, since, said = ("", ""), 0.0, False
        while True:
            self._check_cancelled()
            if self._take_link():
                self.stored.append("link")
                self._phase()
                self._say(SAY_TAKEN)
                return True
            page = self._look("read")
            now = time.monotonic()
            if page is not None:
                self._url = str(page.get("url") or "")
                step = self._step(" ".join(str(page.get("text") or "").lower().split()))
                # A calendar that hides its link has the time of its own page, not what is left of the last one's.
                here = step.name, self._url if step.hidden else ""
                if here != at:
                    at, since, said = here, now, False
                    self._phase()
                if step.hidden and now - since >= step.hidden:
                    return False
                if now - since >= step.after:
                    if step.say and not said:
                        said = True
                        self._say(step.say)
                    self._point(step.pointers)
                    self._help(step.hint)
            if now >= deadline:
                raise _Stop(False, SAY_GAVE_UP)
            self._nap(PAUSE_S)

    def _step(self, text: str) -> Step:
        if not re.search(self.site, self._url):
            return AWAY
        if not re.search(self.site + self.settings, self._url):
            return Step("elsewhere", hint=self.hint_open)
        return self.step(text)

    def _take_link(self) -> bool:
        """Take the link off the settings page. One that is connected already is no reason to stop: the person can
        choose another calendar on the same page."""
        got = self._call("take", CALL_S, grace=STORE_GRACE_S, pattern=self.link, url=self.site + self.settings,
                         into={"connection": self.cid, "name": "link"})
        if got.get("stored") is True:
            return True
        if got.get("why") == AGAIN and not self.lists:     # it did not work, and its own connection is looked at now
            self.needless = True
            raise _Stop(True, AGAIN)
        self.refused = got.get("why") in (ALREADY, AGAIN)
        if got.get("found") and not self.refused:
            raise _Stop(False, f"{_sentence(got.get('why'), 'The link could not be stored.')} {SAY_STOPPED}")
        return False

    def _help(self, sentence: str) -> None:
        if (sentence and not self._pointed_here and not self._hinted
                and time.monotonic() - self._started >= HINT_AFTER_S):
            self._hinted = True
            self._say(sentence)

    def _place(self, words: str) -> dict | None:
        """Where the button or the field with these words is on the page."""
        return (self._look("find", text=words) or {}).get("rect")

    # -- the end --

    @staticmethod
    def _state(row: dict) -> tuple[str, str]:
        return str(row.get("state") or ""), protocol.one_line(row.get("note"), 160)

    def _connection(self) -> dict:
        rows = self._ask("connections").get("connections")
        found = next((r for r in rows or [] if isinstance(r, dict) and r.get("id") == self.cid), None)
        if found is None:
            raise _Stop(False, "That connection is not there any more.")
        return found

    def _finish(self) -> dict:
        """The link is in: wait for the calendar to be read once, and say what came of it. A service that is away just
        now (it is started anew) has the link when it is back."""
        deadline = time.monotonic() + CONNECTION_WAIT_S
        while True:
            try:
                row = self._connection()
            except _NotReady:
                row = {}
            state, note = self._state(row)
            late = time.monotonic() >= deadline
            if state == "ok":
                name = protocol.one_line(row.get("name"), 60)
                sentence = f"Your calendar “{name}” is connected." if name else "Your calendar is connected."
                return {"ok": True, "say": f"{sentence} {note}".strip()}
            # What was wrong before the new link was looked at is not what came of it.
            if state in ("error", "blocked") and (late or (state, note) != self._was):
                raise _Stop(False, f"The calendar could not be read: “{note}”" if note
                            else "The calendar could not be read.")
            if late:
                return {"ok": False, "waits": True, "say": f"The private link is stored. {note}" if note else SAY_UNREAD}
            self._nap(PAUSE_S)

    def _where(self) -> str:
        return "The private link is stored. " if self.stored else ""

    # -- calls --

    def _ask(self, op: str, grace: float = 0.0, **args) -> dict:
        """One call to the connection service, on a thread of its own as `_call` has for the browser service: a
        service that is slow to answer does not hold up the person calling setup off. Once the link is stored, one that
        does not answer is no reason to stop (`_NotReady`)."""
        self._check_cancelled()
        box: dict = {}

        def work():
            try:
                box["result"] = self.c.request(op, ASK_S, **args)
            except BaseException as e:  # noqa: BLE001 - handed to the thread that asked
                box["error"] = e

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        stop_at = None
        while worker.is_alive():
            worker.join(0.05)
            if self.cancelled():
                stop_at = stop_at or time.monotonic() + grace
                if time.monotonic() >= stop_at:
                    raise _Stop(False, SAY_STOPPED)
        if "error" in box:
            if self.stored and isinstance(box["error"], connect_client.ConnectUnavailable):
                raise _NotReady
            raise _Stop(False, _sentence(box["error"], "Connections could not be asked just now."))
        return box["result"] if isinstance(box.get("result"), dict) else {}


class _Google(_CalendarSetup):
    pages = "https://calendar.google.com/calendar/"
    site, settings = r"^https://calendar\.google\.com/", r"calendar/(?:u/\d+/)?r/settings"
    link = (r"(?<![A-Za-z0-9])https://calendar\.google\.com/calendar/ical/[A-Za-z0-9%@._+~=-]{1,300}"
            r"/private-[0-9a-f]{16,64}/basic\.ics(?![A-Za-z0-9])")
    say_open, say_hidden, say_held = SAY_GOOGLE, SAY_GOOGLE_HIDDEN, SAY_GOOGLE_HELD
    hint_open = "Open Settings, behind the gear at the top of Google Calendar."

    def address(self) -> str:
        return self.pages + "r/settings"

    def day(self) -> str:
        return self.pages + "r/day"

    def step(self, text: str) -> Step:
        if self.refused:
            return Step("already", say=SAY_GOOGLE_ALREADY)
        if SECRET_WORDS.lower() in text:
            return Step("show", self._eye(), SAY_SHOW, after=SHOW_AFTER_S)
        if PUBLIC_WORDS.lower() in text:
            # A holiday calendar or a colleague's looks like this too, and the person's own may be the next they press.
            return Step("hidden", say=SAY_GOOGLE_UNSHOWN, after=UNSHOWN_AFTER_S, hidden=UNCHOSEN_AFTER_S)
        if "integrate calendar" in text:
            return Step("integrate", (("Integrate calendar", "Yours: Integrate calendar", None),), SAY_INTEGRATE,
                        "Look for Integrate calendar on the page.")
        return Step("choose", (("Settings for my calendars", "Yours: choose the calendar", None),),
                    hint="Look for Settings for my calendars on the left, and choose the calendar there.")

    def _eye(self) -> tuple:
        """The control that shows the address: one that says so, or one with a plain word in the row of the field. The
        same word may stand elsewhere on the page, and that is not what to press."""
        field = self._place(SECRET_WORDS)
        for words in ("Show secret address", "Show", "Reveal"):
            at = self._place(words)
            if at and ("secret" in words or (field and abs(at["y"] - field["y"]) < ROW_PX)):
                return ((words, "Yours: Show", None),)
        return ()


class _Outlook(_CalendarSetup):
    # A personal account and a work account are signed in at different addresses.
    pages: ClassVar[dict[str, str]] = {"outlook.office.com": "https://outlook.office.com/calendar/",
                                       "outlook.office365.com": "https://outlook.office365.com/calendar/",
                                       "outlook.live.com": "https://outlook.live.com/calendar/0/"}
    site = r"^https://outlook\.(?:live\.com|office\.com|office365\.com|cloud\.microsoft)/"
    settings = r"[^?#]*/options/calendar/"
    link = (r"(?<![A-Za-z0-9])https://outlook\.(?:live|office|office365)\.com/owa/calendar/"
            r"(?:[A-Za-z0-9%@._+~=-]{1,200}/){1,5}calendar\.ics(?![A-Za-z0-9])")
    say_open, say_hidden, say_held = SAY_OUTLOOK, SAY_OUTLOOK_HIDDEN, SAY_OUTLOOK_HELD
    lists = True
    hint_open = "Open Settings, behind the gear at the top of Outlook, then Calendar, then Shared calendars."

    def address(self) -> str:
        """On the Outlook that is open in the browser already, when one is."""
        try:
            tabs = self._call("tabs").get("tabs")
        except (_Stop, _NotReady, _NotThere):       # no browser yet: `open` starts it, or says what is wrong
            self._check_cancelled()
            tabs = None
        urls = [t.get("url") for t in tabs or [] if isinstance(t, dict)]
        return self._own(*urls) + "options/calendar/SharedCalendars"

    def day(self) -> str:
        return self._own(self._url) + "view/day"

    def _own(self, *urls) -> str:
        """The address of ours that is on the host of the first of `urls` on one, else a work account's."""
        hosts = [_host(url) for url in urls]
        return next((self.pages[h] for h in hosts if h in self.pages), self.pages["outlook.office.com"])

    def step(self, text: str) -> Step:
        if "publish" in text:
            # The page of a calendar that has a link says Unpublish, which is not what to point at.
            other = "unpublish" in text and self._place("Unpublish") == self._place("Publish")
            return Step("already" if self.refused else "publish",
                        () if other else (("Publish", "Yours: Publish", None),),
                        SAY_OUTLOOK_ALREADY if self.refused else "", "Look for Publish a calendar on the page.")
        if "share a calendar" in text:
            return Step("hidden", hidden=HIDDEN_AFTER_S)
        if "shared calendars" in text:
            return Step("bare", hidden=BARE_AFTER_S)
        return AWAY


PROVIDERS = {"google": _Google, "outlook": _Outlook}


def _host(url) -> str:
    try:
        return (urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


def run_setup(connection_id: str, provider: str, say, cancelled=lambda: False, *, browserd=None, connect=None) -> dict:
    """Walk the person through `provider`'s settings ("google" or "outlook") and give the calendar's private link to
    `connection_id`, or the address of its own page when the link is hidden. `say(sentence)` is told what is happening;
    `cancelled()` is asked all the time and ends it at once. Blocking. {"ok", "say": the last sentence}, and with them
    "drop": True when there was nothing to give the connection, so that it is not to be kept if it is still new, or
    "waits": True when the link is stored and the calendar was not reached yet."""
    kind = PROVIDERS.get(provider) if isinstance(provider, str) else None
    if kind is None:
        return {"ok": False, "say": "I can take a calendar's private link from Google and from Outlook."}
    run = kind(connection_id, say, cancelled, browserd or browserd_client, connect or connect_client)
    try:
        result = run.go()
    except _Stop as stop:
        result = {"ok": stop.ok, "say": stop.sentence}
    except Exception:  # noqa: BLE001 - as slack_setup.run_setup: a sentence, never a trace
        result = {"ok": False, "say": f"{run._where()}Setup could not go on just now."}
    finally:
        run.close()
    return {**result, "drop": True} if run.needless else result


# -- a private link as text --

MAX_LINK = 2000            # what the connection service takes
CLIP_SECONDS = 2.0
CLIP_BYTES = 16_000
CLIP_LINES = 5

# The path of a calendar file: one with its name, Google's, Moodle's, Canvas's, Nextcloud's. iCloud's has a host too.
_FILE_PATH = re.compile(r"[^/]\.ics(?:/|$)|/ical/|/calendar/export_execute\.php$|/feeds/calendars/"
                        r"|/public-calendars/\w", re.IGNORECASE)
_ICLOUD_PATH = re.compile(r"/published/\d+/\w")
# Outlook's published calendars. Whatever file is asked for there, the folder is the key, and calendar.ics in it is the
# calendar. Not the page where a business takes appointments, which has an address beside them and is for everybody.
_OUTLOOK_PATH = re.compile(r"/owa/calendar/(?![^/]+/bookings(?:/|$))[^/]+/[^/]", re.IGNORECASE)
_PUBLIC_PATH = re.compile(r"/ical/[^/]+/public/")      # the address Google gives to everybody
# GitHub names a version of a file by a long run in its path, and that is no key.
_GITHUB = ("github.com", "raw.githubusercontent.com")

# The part nobody guesses, where the address says which it is: what Google calls private, the name of a calendar that
# Nextcloud shares, TeamUp's, a parameter that is called a key, a UUID, and any sixteen digits of a hex number.
_KEY = re.compile(r"/private-[0-9a-f]{6,}\b|/public-calendars/\w{8}|/feed/ks[0-9a-z]{12}"
                  r"|(?:key|token|secret|auth|pass|password|sig|signature)=[^&\s]{8}"
                  r"|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
                  r"|(?<![0-9a-z])(?=[0-9]*[a-f])(?=[a-f]*[0-9])[0-9a-f]{16,}(?![0-9a-z])", re.IGNORECASE)
# And where it does not say so: sixteen or more letters and digits that are neither words nor numbers (`_random`), nor
# a day and an hour, which the file of one concert is often called by.
_LONG = re.compile(r"[A-Za-z0-9_-]{16,}")
_TURN = re.compile(r"(?<=[0-9])(?=[A-Za-z])|(?<=[A-Za-z])(?=[0-9])|(?<=[a-z])(?=[A-Z])")
_MOMENT = re.compile(r"(?<![A-Za-z0-9])[0-9]{8}T[0-9]{4,6}Z?(?![A-Za-z0-9])")

# Text between the marks that are never part of an address.
_RUN = re.compile(r"[^\s\x00-\x1f\x7f<>\"{}|\\^`“”‘’„«»]{20,}")
# Where an address begins: at its scheme, at what is left of one, or at a host's name that is in no other address.
_HOST = r"(?=[\w-]+(?:\.[\w-]+)+(?::[0-9]{1,5})?/)"
_BEGINS = re.compile(rf"(?:https?|webcals?)://|(?:://?|//){_HOST}|(?<![\w./@%-]){_HOST}", re.IGNORECASE)
# Where the path of a calendar file ends when something is written right behind it.
_ENDS = re.compile(r"(\.(?:ics|html)(?:(?![\w/-])|(?=_+$))"
                   r"|/(?:published/[0-9]+|public-calendars)/[\w%=~-]+(?![\w%=~/-])).+", re.IGNORECASE | re.ASCII)
_TAIL = re.compile(r"(?<![^\w/=&%+$-])[^\w/=&%+$-]+$", re.ASCII)      # a full stop, a bracket, words in another script


def _address(token: str, schemes: tuple) -> str | None:
    """`token` as an https address with a host and nobody's name before it, or None."""
    scheme, mark, rest = token.partition("://")
    if (not mark or scheme.lower() not in schemes or len(token) > MAX_LINK or not token.isprintable()
            or re.search(r"\s", token)):
        return None
    link = f"https://{rest.partition('#')[0]}"
    try:
        parts = urlsplit(link)
        good = bool(parts.hostname) and "@" not in parts.netloc and parts.port != 0
    except ValueError:
        return None
    return link if good else None


def _is_file(link: str) -> bool:
    parts = urlsplit(link)
    host = parts.hostname or ""
    return bool(_FILE_PATH.search(parts.path)
                or ((host == "icloud.com" or host.endswith(".icloud.com")) and _ICLOUD_PATH.match(parts.path)))


def clean_link(text) -> str | None:
    """The address of a calendar file, when that is all `text` is: `webcal://` becomes `https://`. None for anything
    else, a calendar's web page included."""
    if not isinstance(text, str):
        return None
    link = _address(text.strip().strip("<>\"'"), ("https", "webcal", "webcals"))
    return link if link and _is_file(link) else None


def _random(words: str) -> bool:
    """Is there a run in `words` that was drawn and not written? In one that was, letters and digits, or small letters
    and capitals, change places again and again, where a name with a year behind it has one or two such places. The
    shorter the run, the more of them it takes. A dash may stand in a key as well as between words, so what is drawn
    between the dashes is added up."""
    for run in _LONG.findall(_MOMENT.sub(" ", words)):
        drawn = (len(part) for part in re.split("[-_]", run)
                 if len(_TURN.findall(part)) >= (2 if len(part) >= 20 else min(3, len(part) / 6)))
        if sum(drawn) >= 16:
            return True
    return False


def _addresses(text: str):
    """What may be an address in `text`, from its host on, in the order they begin. One can begin behind a word or a
    comma, and one in the query of another comes twice: in the whole, and then alone. Each other one ends where the next
    begins, so all of them together are not much longer than the text."""
    for match in _RUN.finditer(text):
        # Of each: where it begins, where its host does, whether it is in a query, which `query` is the place of.
        run, begins, query = match.group(0), [], -1
        for at in _BEGINS.finditer(run):
            inside = bool(begins) and query < at.start() and run[at.start() - 1] in "=?"
            begins.append((at.start(), at.end(), inside))
            if not inside and query < at.end():
                query = run.find("?", at.end())
                query = len(run) if query < 0 else query
        found, near, far = [], len(run), len(run)       # the next address, and the next that is not in a query
        for start, host, inside in reversed(begins):
            found.append(run[host:min(near if inside else far, host + MAX_LINK - len("https://"))])
            near, far = start, far if inside else start
        yield from reversed(found)


def _kept(address: str) -> str | None:
    """The private link that `address`, which begins with its host, is or leads to. None when it is not one."""
    host, _, rest = address.partition("#")[0].partition("/")
    path, mark, query = rest.partition("?")
    if end := _ENDS.search(f"/{path}"):
        path, mark, query = f"/{path}"[1:end.end(1)], "", ""
    link = _address(_TAIL.sub("", f"https://{host.rpartition('@')[2].lstrip('_-')}/{path}{mark}{query}"), ("https",))
    if link is None:
        return None
    parts = urlsplit(link)
    if _OUTLOOK_PATH.match(parts.path):
        folder, _, name = parts.path.rpartition("/")
        return link if name.lower().endswith(".ics") else f"https://{parts.netloc}{folder}/calendar.ics"
    if not _is_file(link) or _PUBLIC_PATH.search(parts.path):
        return None
    words = unquote(f"?{parts.query}" if parts.hostname in _GITHUB else f"{parts.path}?{parts.query}")
    return link if _KEY.search(words) or _random(words) else None


def private_link(text) -> str | None:
    """The private calendar link in what somebody typed or pasted, wherever in it the link stands, as `clean_link` gives
    it. Only the address of a calendar file with a key in it: any other address is None, and so is the one a calendar
    gives to everybody. When it cannot be told, the words are kept back: a key that goes on cannot be called back. It
    takes no longer than the text is long."""
    if not isinstance(text, str):
        return None
    text = plaintext.strip(text).replace("\\/", "/").replace("&amp;", "&")      # as JSON and a page's source write it
    for _ in range(3):                     # as it stands, and as another address holds it: escaped, once or twice
        for address in _addresses(text):
            if link := _kept(address):
                return link
        plain = unquote(text)
        if plain == text:
            break
        text = plain
    return None


def is_private_link(text) -> bool:
    """Is there a private calendar link in `text`? What the pill asks before the words go anywhere."""
    return private_link(text) is not None


def read_clipboard() -> str:
    """The first lines of what was copied, "" when that is nothing, not text, or not to be had in time (the program it
    was copied in is asked for it, and may not answer). Blocking, so agentd calls it in a thread."""
    exe = shutil.which("wl-paste")
    if exe is None:
        return ""
    try:
        proc = subprocess.Popen([exe, "--no-newline", "--type", "text"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return ""
    data, deadline = b"", time.monotonic() + CLIP_SECONDS
    try:
        poll = select.poll()
        poll.register(proc.stdout, select.POLLIN)
        while len(data) < CLIP_BYTES:
            left = deadline - time.monotonic()
            if left <= 0 or not poll.poll(left * 1000):
                return ""
            chunk = os.read(proc.stdout.fileno(), CLIP_BYTES - len(data))
            if not chunk:
                break
            data += chunk
    except OSError:
        return ""
    finally:
        proc.kill()
        proc.stdout.close()
        proc.wait()
    return "\n".join(data.decode(errors="replace").splitlines()[:CLIP_LINES])
