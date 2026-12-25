"""The calendar driver: one calendar, read from its private link (docs/CALENDAR.md, "The connection" and "The look").

The link is the address of a calendar file (iCalendar), and whoever holds it can read the calendar. A look fetches the
file, has it read by a child process and hands the service what came out. Between looks nothing happens: the copy the
service keeps is what answers `today`, with or without a network.

The rules it keeps:

- The link is a key. It lives in `self.secrets` and in the request that uses it. No sentence, log line or exception
  text made here holds it, or the calendar's id, which is part of it: a failure is logged by its kind and nothing else,
  and httpx, which would write every address it asks for at the level "info", is told not to.
- `https` only, to the end of every redirect. The whole look has a time and a size it may take, the size counted after
  unpacking, so neither a slow server nor a small file that unpacks into a huge one costs more than its look.
- The file is other people's words in a format with recurrence rules, so it is never read in this process, whose loop
  also carries Slack: `python -m bombadil.connect.ics` gets it on stdin, answers in one line of JSON, and is killed when
  it takes too long. Its stderr goes nowhere, since a traceback would hold what the calendar says.
- The same file is read once a day. Google writes the time of the request into every event it sends (DTSTAMP), so those
  lines are left out when two files are compared. On a new day it is read again all the same: the window moved.
- A copy that could not be renewed is kept, and only its age is said. Nothing here lets go of an event because a look
  failed.

What it hands over, beside its state: {"push": "copy", "copy": {"name", "provider", "events", "busy_only", "as_of",
"until", "window": [from, to]}} after a file was read (`until` is how far it is whole, as the reader says it), {"push":
"copy_seen", "as_of"} when the file was the same, and {"push": "page", "page", "provider"} for a calendar that hides its
link. It waits until the service has kept each of them, so what it says next about itself is said of a copy that is there.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import os
import re
import sys
import weakref
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar
from urllib.parse import parse_qs, unquote, urlsplit
from zoneinfo import ZoneInfo

from .. import paths
from .driver import Driver
from .protocol import MAX_NAME, log, one_line, web_url

SRC = Path(__file__).resolve().parents[2]     # the folder `bombadil` is in, which the child is started in
AHEAD_DAYS = 45
MAX_REDIRECTS = 3
ANSWER_MAX = 32 << 20           # what the reader may answer: 2000 events with long notes are half of it
STALE = 86400.0                 # a copy older than this says since when
LOOKS, READERS = 2, 1           # at the same time, over every calendar: a look holds a file, and a reader up to 150 MB

HIDDEN = "This calendar hides its private link, so today leads to its own page."
BUSY_ONLY = "This link gives busy times only, so events have no names."
UNREACHED = "I can't reach that calendar yet. I'll keep trying."
UNREAD = "I could not read that calendar yet. I'll keep trying."
# What stands in the way for good, until the person or the calendar changes it: the state is `error`, with these words.
FAULTS = {"gone": "The private link of this calendar no longer works. Connect it again.",
          "not_a_calendar": "That link does not lead to a calendar.",
          "too_big": "That calendar is too big to keep a copy of."}
# How long before the next look after one that failed: the first wait and the longest, doubling between them. What is not
# here waits the usual quarter of an hour. A look with no network costs nobody anything, and the network is often a
# few seconds behind a machine that starts or wakes, so that one is tried again soon.
WAITS = {"offline": (60.0, 900.0), "busy": (900.0, 7200.0), "unread": (900.0, 7200.0), "too_big": (900.0, 7200.0)}

NAMES = {"google": "Google Calendar", "outlook": "Outlook", "canvas": "Canvas", "moodle": "Moodle"}
_HOSTS = (("google", ("calendar.google.com",)), ("icloud", ("icloud.com",)), ("canvas", ("instructure.com",)),
          ("outlook", ("outlook.com", "outlook.live.com", "outlook.office.com", "outlook.office365.com",
                       "outlook.office365.us", "outlook.cloud.microsoft", "partner.outlook.cn")))
# A school keeps Canvas and Moodle on a host of its own, so these two are also known by the path of their files.
_CANVAS_PATH = re.compile(r"/feeds/calendars/\w+\.ics")
_MOODLE_PATH = re.compile(r".*/calendar/export_execute\.php")
# A mailbox, a key, and at Outlook.com, where the mailbox is zeros for everybody, whose account it is.
_MAILBOX = re.compile(r"/owa/calendar/([^/]+)/[^/]+/(?:(cid-[^/]+)/)?[^/]+", re.IGNORECASE)
_ADDRESS = re.compile(r"[^@\s/]+@[^@\s/]+\.[^@\s/]+")
_STAMP = re.compile(rb"^DTSTAMP[^\r\n]*", re.MULTILINE)

_SALT = os.urandom(16)           # made anew with each start, see `account_of`
_gates: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()     # a loop -> how many may look, and how many read


class _Trouble(Exception):
    """A look that gave no copy. `kind` says what stood in the way: gone, not_a_calendar and too_big are FAULTS,
    busy is a server that asked for time, offline is no answer, unread is a reader that did not finish. The text of
    the exception is the kind and nothing foreign, so it can be logged whole."""

    def __init__(self, kind: str, wait: float = 0.0):
        super().__init__(kind)
        self.kind, self.wait = kind, wait


# -- the machine's zone, and the window --

def zone_name() -> str:
    """The machine's own zone by its name, asked for again at every look: /etc/localtime is a link into the zone
    files, and this process does not hear that it was changed. TZ comes first, as it does for the C library."""
    link = paths.localtime_link()
    targets = [os.environ.get("TZ", "").lstrip(":")]
    with contextlib.suppress(OSError):
        targets.append(os.readlink(link))
    targets.append(os.path.realpath(link))
    for target in targets:
        name = target.rpartition("zoneinfo/")[2].removeprefix("posix/").removeprefix("right/")
        with contextlib.suppress(KeyError, ValueError, OSError):   # not a zone, no such zone, a folder of zones
            if name:
                return ZoneInfo(name).key
    return "UTC"


def window(now: float, zone: ZoneInfo) -> tuple[float, float]:
    """The time a copy is kept of: from the start of yesterday to the end of the day AHEAD_DAYS from now."""
    today = datetime.fromtimestamp(now, zone).date()

    def midnight(days: int) -> float:
        day = today + timedelta(days=days)
        return datetime(day.year, day.month, day.day, tzinfo=zone).timestamp()
    return midnight(-1), midnight(AHEAD_DAYS + 1)


def since(then: float, now: float, zone: ZoneInfo) -> str:
    """"Tue 18:00", or "3 Dec" once the day's name could be another week's."""
    when = datetime.fromtimestamp(then, zone)
    return when.strftime("%a %H:%M") if now - then < 6 * 86400 else f"{when.day} {when:%b}"


# -- what a link says --

def provider_of(link: str) -> str:
    """Whose calendar this is, from its link."""
    try:
        parts = urlsplit(link)
        host, path = (parts.hostname or "").lower(), parts.path
    except ValueError:
        return "other"
    for provider, hosts in _HOSTS:
        if any(host == known or host.endswith("." + known) for known in hosts):
            return provider
    if host == "www.google.com" and path.startswith("/calendar/"):
        return "google"
    if "moodle" in host.split(".") or _MOODLE_PATH.fullmatch(path):
        return "moodle"
    if "canvas" in host.split(".") or _CANVAS_PATH.fullmatch(path):
        return "canvas"
    return "other"


def google_id(link: str) -> str:
    """The id of the calendar a Google link is of, which is the part of its path after /ical/. "" when it has none."""
    try:
        parts = urlsplit(link).path.split("/")
        return one_line(unquote(parts[parts.index("ical") + 1]), MAX_NAME)
    except (ValueError, IndexError):
        return ""


def account_of(link: str, name: str) -> str:
    """The same for two links of one calendar, the second made because the first was reset, and "" when a link has
    nothing in it but its key. Google puts the calendar's id beside the key; Moodle the person's number, and what of
    theirs is in the file; and Outlook the mailbox, or the account it is of. That has several calendars, so there the
    `name` counts too. It is a digest that means nothing to another process: what it is made of is part of a private
    link."""
    parts, provider = urlsplit(link), provider_of(link)
    if provider == "google":
        owner = google_id(link).lower()
    elif provider == "moodle":
        person, *choice = (parse_qs(parts.query).get(key, [""])[0] for key in ("userid", "preset_what", "preset_time"))
        owner = person and " ".join([parts.hostname or "", person, *choice])
    else:
        found = _MAILBOX.match(parts.path)
        mailbox = unquote(found[1]).lower() if found else ""
        whose = mailbox if mailbox.strip("0-") else (found and found[2] or "").lower()
        owner = whose and f"{whose} {name}"
    return hashlib.blake2b(f"{provider} {owner}".encode(), key=_SALT, digest_size=8).hexdigest() if owner else ""


def is_person(calendar_id: str) -> bool:
    """Whether a Google calendar's id is a person's address: a calendar that belongs to nobody (a group's, a holiday
    list's, a room's) has an address too, at Google's own calendar host."""
    return bool(_ADDRESS.fullmatch(calendar_id)) and not calendar_id.lower().endswith("calendar.google.com")


def fingerprint(body: bytes | bytearray, days: str) -> bytes:
    """What tells two files apart: all of it but the times they were made (DTSTAMP), and the `days` it is read for (the
    zone, and where the window begins)."""
    digest = hashlib.sha256(days.encode() + b"\n")
    at = 0
    for match in _STAMP.finditer(body):
        digest.update(memoryview(body)[at:match.start()])
        at = match.end()
    digest.update(memoryview(body)[at:])
    return digest.digest()


def _gate(which: int) -> asyncio.Semaphore:
    """The place to wait for one's turn to look (0) or to have a file read and its events kept (1), one for all
    calendars of this process: twenty of them that wake together would otherwise hold twenty files."""
    loop = asyncio.get_running_loop()
    if loop not in _gates:
        _gates[loop] = asyncio.Semaphore(LOOKS), asyncio.Semaphore(READERS)
    return _gates[loop][which]


def _step_back(pid: int) -> None:
    """The reader is the one to go first: behind everything else for the processor, and the one the kernel takes when
    the service's memory runs out, so a calendar made to hurt costs its own look and not the service."""
    with contextlib.suppress(OSError):
        os.setpriority(os.PRIO_PROCESS, pid, 10)
    with contextlib.suppress(OSError):
        Path(f"/proc/{pid}/oom_score_adj").write_text("1000")


class CalendarDriver(Driver):
    kind = "calendar"
    secret_rules: ClassVar[dict[str, str]] = {"link": "https://", "page": "https://"}
    bad_secret = "That is not a calendar's link. Copy it again."

    every = 900.0               # between looks, by the wall clock
    fresh = 120.0               # a copy younger than this is not looked at again because somebody asked
    tick = 60.0                 # how often the wall clock is asked: a machine that slept looks within this long
    fetch_seconds = 30.0
    read_seconds = 30.0
    max_bytes = 20 << 20
    reader: ClassVar[list[str]] = [sys.executable, "-m", "bombadil.connect.ics"]
    transport = None            # httpx's own, which speaks TLS to the internet

    def __init__(self, conn, secrets, emit, clock):
        super().__init__(conn, secrets, emit, clock)
        self._name = one_line(conn.get("name"), MAX_NAME)
        self._told = (self.state, self.note, self._name)     # what the service was last sent
        self._as_of = float(conn.get("as_of") or 0.0)        # the last look that worked
        self._busy_only = self.note == BUSY_ONLY
        self._link = self._page = ""                          # what the driver is running on: digests, never the values
        self._tried = float("-inf")
        self._wait = self.every
        self._trouble = ""                                    # what stood in the way last time, and how often in a row
        self._fails = 0
        self._last: tuple[bytes, str] | None = None           # the file read last, and what was wrong with it
        self._wake = asyncio.Event()
        self._run: asyncio.Task | None = None
        self._looking = False
        self._closed = False
        self._turn = asyncio.Lock()     # start, stop and a new secret each end one loop and may begin another: in turn

    # -- life --

    async def start(self) -> None:
        async with self._turn:
            self._closed = False
            link, page = self._secret("link"), self._secret("page")
            self._link, self._page = _digest(link), _digest(page)
            if page and (self.state == "blocked" or not link):
                await self._hide(page)
            elif link:
                if self.state not in ("ok", "error") or (self.state == "error" and self.note not in FAULTS.values()):
                    self._set_state("ok" if self._as_of else "setup", "")
                self._begin()
            else:
                self._set_state("setup", "")

    async def stop(self) -> None:
        self._closed = True
        async with self._turn:
            await self._halt()

    async def secrets_changed(self) -> None:
        """A new link is looked at now. A page is for a calendar with no link that works: one that is being read is
        left as it is."""
        async with self._turn:
            if self._closed:
                return
            link, page = self._secret("link"), self._secret("page")
            before = self._link, self._page
            self._link, self._page = _digest(link), _digest(page)
            if link and (self._link != before[0]
                         or (self._page == before[1] and self.state not in ("ok", "blocked"))):
                await self._halt()
                self._last, self._fails, self._trouble = None, 0, ""
                if self.state != "ok":     # what was wrong with the old one is not said of this one, nor how old it was
                    self._as_of = 0.0
                    self._set_state("setup", "")
                self._begin()
            elif page and self._page != before[1] and self.state != "ok":
                await self._halt()
                await self._hide(page)

    @classmethod
    def clean_secret(cls, name: str, value: str) -> str:
        """An address with a host, as `https`: `webcal` is how a calendar's address is spelled for a calendar program.
        The host is in small letters and a link has no `#` part, so that the same link is the same text."""
        scheme, mark, rest = value.partition("://")
        if not mark or scheme.lower() not in ("https", "webcal", "webcals"):
            return ""
        host, slash, path = rest.partition("/")
        value = f"https://{host if '@' in host else host.lower()}{slash}{path}"
        return web_url(value.partition("#")[0] if name == "link" else value) or ""

    def _secret(self, name: str) -> str:
        try:
            value = self.secrets.get(name)
        except Exception:  # noqa: BLE001 - what a store that fails says may hold the value
            value = None
        return value if isinstance(value, str) and value.startswith(self.secret_rules[name]) else ""

    def _begin(self) -> None:
        self._wake.clear()
        self._run = asyncio.ensure_future(self._keep())

    async def _halt(self) -> None:
        run, self._run = self._run, None
        if run is not None:
            run.cancel()
            await asyncio.gather(run, return_exceptions=True)

    # -- what it says about itself --

    def reads(self) -> str:
        if self.state == "blocked":
            return "Its page, when you ask for today."
        return "Your events, looked at every 15 minutes."

    def account(self) -> str:
        """The same for two connections of one calendar, or "" when that cannot be told, see `account_of`."""
        return account_of(self._secret("link"), self._name)

    def steps(self) -> list[dict]:
        if self.state != "setup" or self._link or self._page:
            return []
        return [{"id": "link", "say": "Give me this calendar's private link."}]

    def _emit(self, push: dict) -> None:
        if not self._closed:
            self.emit(push)

    async def _hand_over(self, push: dict) -> None:
        """Give the service something to keep and wait until it has. Whatever ends the look ends this too."""
        if not self._closed and (kept := self.emit(push)) is not None:
            await kept

    def _set_state(self, state: str, note: str) -> None:
        self.state, self.note = state, note
        told = (state, note, self._name)
        if told != self._told:
            self._told = told
            self._emit({"push": "state", "state": state, "note": note, "name": self._name})

    async def _hide(self, page: str) -> None:
        """The person's account gives no private link: the calendar is its page, and no copy is kept."""
        provider = provider_of(page)
        self._as_of = 0.0
        self._name = NAMES.get(provider, "Calendar")
        await self._hand_over({"push": "page", "page": page, "provider": provider})
        self._set_state("blocked", HIDDEN)

    # -- when to look --

    async def _keep(self) -> None:
        while True:
            await self._look()
            self._wake.clear()     # whoever asked while it looked has been answered by it
            while not self._due():
                left = self._tried + self._wait - self.clock()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._wake.wait(), max(0.01, min(self.tick, left)))
                    self._wake.clear()
                    break

    def _due(self) -> bool:
        """By the wall clock, which goes on while the machine sleeps. One that was set back is a new start."""
        return not 0.0 <= self.clock() - self._tried < self._wait

    def nudge(self, now: bool = False) -> bool:
        """Somebody wants what is newest: look now, unless that was just done or the server asked for time. `now`: the
        person gave the link again, which is worth one look whenever the last one was. True when there is an answer to
        wait for, which the next look that works has: this one, one that is under way, or the one that tries again
        after one that failed."""
        if self._run is None:
            return False
        if now:
            if not self._looking:
                self._fails = max(0, self._fails - 1)     # the last look made again: the waits grow no longer for it
                self._wake.set()
            return True
        if 0.0 <= self.clock() - self._tried < self.fresh:
            return self._looking or bool(self._trouble)
        if self._trouble not in ("busy", "unread", "too_big"):
            self._wake.set()
        return True

    def lost(self) -> None:
        """The service has no copy to go with "it is as it was" (its file was damaged, or would not take the last
        one), so the next look hands the events over whether or not the calendar changed, and it comes now if the last
        one was not just made."""
        self._last = None
        self.nudge()

    # -- one look --

    async def _look(self) -> None:
        self._tried, self._looking = self.clock(), True
        try:
            async with _gate(0):
                await self._renew(self._secret("link"))
        except _Trouble as trouble:
            self._failed(trouble)
        except Exception as e:  # noqa: BLE001 - what went wrong may hold the link or an event: its type is all that is said
            log(f"{self.conn.get('id')}: a look failed ({type(e).__name__})")
            self._failed(_Trouble("unread"))
        else:
            if self._trouble:
                log(f"{self.conn.get('id')}: read again")
            self._trouble, self._fails, self._wait = "", 0, self.every
            self._set_state("ok", BUSY_ONLY if self._busy_only else "")
        finally:
            self._looking = False

    async def _renew(self, link: str) -> None:
        if not link:
            raise _Trouble("unread")     # the store would not give it just now, which says nothing of the link
        body = await self._fetch(link)
        now, zone = self.clock(), ZoneInfo(zone_name())
        start, end = window(now, zone)
        mark = await asyncio.to_thread(fingerprint, body, f"{zone.key} {start}")
        if self._last is not None and self._last[0] == mark:
            if self._last[1]:
                raise _Trouble(self._last[1])
            self._as_of = now
            await self._hand_over({"push": "copy_seen", "as_of": now})
            if self._last is not None:
                return     # else the service had no copy to say that of (`lost`), and the file is here to be read
        provider = provider_of(link)
        calendar_id = google_id(link) if provider == "google" else ""
        header = {"start": start, "end": end, "tz": zone.key, "me": calendar_id if is_person(calendar_id) else "",
                  "provider": provider, "connection": self.conn.get("id", ""), "calendar_id": calendar_id}
        async with _gate(1):     # until they are kept: the events of one calendar can be 30 MB, and two are twice that
            try:
                result = await self._read(header, body)
            except _Trouble as trouble:
                # What is wrong with the file is remembered with it. A reader that did not finish (it could not start,
                # or the kernel took it) says nothing of the file, which is read again as often as WAITS has it.
                self._last = (mark, trouble.kind) if trouble.kind in FAULTS else None
                raise
            self._last = (mark, "")
            await self._took(result, provider, now, (start, end))

    async def _took(self, result: dict, provider: str, now: float, span: tuple[float, float]) -> None:
        self._as_of = now
        self._name = one_line(result.get("name"), MAX_NAME) or NAMES.get(provider, "Calendar")
        self._busy_only = bool(result.get("busy_only"))
        await self._hand_over({"push": "copy", "copy": {
            "name": self._name, "provider": provider, "events": result["events"], "busy_only": self._busy_only,
            "as_of": now, "until": result.get("until"), "window": list(span)}})

    def _failed(self, trouble: _Trouble) -> None:
        if trouble.kind != self._trouble:     # said once, not every quarter of an hour
            log(f"{self.conn.get('id')}: a look failed ({trouble.kind})")
            self._trouble, self._fails = trouble.kind, 0
        self._fails += 1
        first, most = WAITS.get(trouble.kind, (self.every, self.every))
        self._wait = max(min(most, first * 2 ** min(self._fails - 1, 16)), min(trouble.wait, most))
        now = self.clock()
        if trouble.kind in FAULTS:
            self._set_state("error", FAULTS[trouble.kind])
        elif self.state == "error":
            pass     # why it stopped is still the thing to say
        elif not self._as_of:
            self._set_state(self.state, UNREACHED if trouble.kind in ("offline", "busy") else UNREAD)
        elif now - self._as_of >= STALE:
            self._set_state(self.state, f"Not read since {since(self._as_of, now, ZoneInfo(zone_name()))}.")

    # -- fetching --

    async def _fetch(self, link: str) -> bytearray:
        """The file behind the link. httpx is imported here: the fake engine runs on this driver and never fetches."""
        import httpx
        for name in ("httpx", "httpcore"):     # at "info" httpx writes the address of every request it makes
            logging.getLogger(name).setLevel(logging.WARNING)
        headers = {"Accept": "text/calendar, */*", "Accept-Encoding": "gzip", "User-Agent": "Bombadil"}
        try:
            async with asyncio.timeout(self.fetch_seconds), httpx.AsyncClient(
                    timeout=self.fetch_seconds, headers=headers, transport=self.transport) as client:
                url = httpx.URL(link)
                for _ in range(MAX_REDIRECTS + 1):
                    async with client.stream("GET", url) as answer:
                        if answer.status_code not in (301, 302, 303, 307, 308):
                            _check(answer)
                            return await self._body(answer)
                        there = answer.headers.get("location")
                    if not there:
                        break
                    url = url.join(there)
                    if url.scheme != "https" or not url.host:
                        break
        except (httpx.InvalidURL, httpx.UnsupportedProtocol, ValueError):
            pass
        except (httpx.HTTPError, zlib.error, OSError):     # (a time limit is an OSError)
            raise _Trouble("offline") from None
        raise _Trouble("not_a_calendar")     # it leads somewhere else, round in circles, or nowhere

    async def _body(self, answer) -> bytearray:
        """What was sent, unpacked here a piece at a time and never past the limit, whatever the pieces unpack into."""
        coding = answer.headers.get("content-encoding", "").strip().lower()
        if coding not in ("", "identity", "gzip", "x-gzip", "deflate"):
            raise _Trouble("not_a_calendar")
        unpack = zlib.decompressobj(wbits=47) if coding not in ("", "identity") else None
        body = bytearray()
        async for piece in answer.aiter_raw():
            body += unpack.decompress(piece, self.max_bytes + 1 - len(body)) if unpack else piece
            if len(body) > self.max_bytes:
                raise _Trouble("too_big")
        if unpack is not None and not unpack.eof:
            raise _Trouble("offline")     # it broke off in the middle
        return body

    # -- reading: in a process of its own --

    async def _read(self, header: dict, body: bytearray) -> dict:
        """The events in the file, as the reader found them: {"name", "events", "busy_only", "dropped", "until"}."""
        child = None
        try:
            async with asyncio.timeout(self.read_seconds):
                child = await asyncio.create_subprocess_exec(
                    *self.reader, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL, cwd=SRC, env={**os.environ, "PYTHONPATH": str(SRC)})
                _step_back(child.pid)
                _, said = await asyncio.gather(_tell(child.stdin, header, body), _hear(child.stdout))
            answer = json.loads(said)
        except (OSError, ValueError, RecursionError):     # too long, killed, or not a line of JSON
            raise _Trouble("unread") from None
        finally:
            if child is not None and child.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    child.kill()
                while await child.stdout.read(1 << 18):      # (in Python 3.14 wait() is not over before what it said
                    pass                                     # has been read to its end)
                await child.wait()
        answer = answer if isinstance(answer, dict) else {}
        result = answer.get("result") if answer.get("ok") is True else None
        if isinstance(result, dict) and isinstance(result.get("events"), list):
            return result
        kind = answer.get("error")     # the reader says why by one of these words, or by none it can account for
        raise _Trouble(kind if kind in ("not_a_calendar", "too_big") else "unread")


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest() if value else ""


def _check(answer) -> None:
    """Raises what an answer that is not a file means."""
    status = answer.status_code
    if status in (401, 403, 404, 410):
        raise _Trouble("gone")
    if status in (408, 425, 429) or status >= 500:
        try:
            wait = float(answer.headers.get("retry-after", ""))
        except ValueError:
            wait = 0.0
        raise _Trouble("busy", wait if 0.0 <= wait < 1e6 else 0.0)
    if status != 200:
        raise _Trouble("not_a_calendar")


async def _tell(stdin: asyncio.StreamWriter, header: dict, body: bytearray) -> None:
    """The header and the file, a piece at a time. A reader that has seen enough stops listening, which is its right."""
    with contextlib.suppress(OSError):
        stdin.write(json.dumps(header).encode() + b"\n")
        for at in range(0, len(body), 1 << 18):
            stdin.write(memoryview(body)[at:at + (1 << 18)])
            await stdin.drain()
        stdin.close()
        await stdin.wait_closed()


async def _hear(stdout: asyncio.StreamReader) -> bytearray:
    said = bytearray()
    while piece := await stdout.read(1 << 18):
        said += piece
        if len(said) > ANSWER_MAX:
            raise ValueError("more than a calendar's worth")
    return said
