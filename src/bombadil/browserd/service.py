"""bombadil-browserd: the browser service (docs/CONNECT.md, "The browser service").

One user service holds a connection to the panel's Chromium over its DevTools websocket and answers on
browserd.sock in JSON lines, the shape of connect.sock: {"id", "op", ...} gets {"id", "ok": true, "result"} or
{"id", "ok": false, "error": "a sentence", "code"}. A no to the hands has a "went" too when their press, key or
words had gone out before they were stopped (`Hand.went`). It has two halves with no page in common:

- The reading half lets the Slack setup recipe (connect/slack_setup.py) open a page, read it, point at a
  button the person is to press, wait for the next page, and take a token off a page into the connection
  service. Each op is one `_op_<name>` here: status, open, tabs, read, find, point, unpoint, wait, take. It
  never clicks, types or navigates a page by itself. Three more serve the agent's setting-up (agentd's
  connect_start): hands_take (a token from the hands' own page into the connection service), gate (is the page still
  asking the person to sign in?) and exposed (does a page on the screen show a key, so that no picture is taken?).
- The hands click, type and scroll for one turn at a time, in the person's sight and until the person reaches
  for the page: the ops that begin with `hands_`, which are in hands.py. They stop at a button that reaches
  other people, and they never touch the tab that the setup of a connection is using (`_setups`).

Why it is shaped this way:

- It never runs a script a caller supplied: callers pass data (a word, a selector, a regex, the text to type),
  and the only code that reaches a page is the fixed set in overlay.py and handpage.py, with the data as a
  JSON literal. A request with an argument an op does not take is refused. A page opens through
  `browser.open_url`, so the panel slides in as it does for every link.
- Only the person's own processes may ask: a peer of another uid is closed at once (SO_PEERCRED), and the
  socket is 0600. A peer inside an agent's turn (its cgroup is a turn's scope, looked at again for every
  request, and failing closed) is refused too: the one caller there is, agentd, is no turn's process, and a
  turn that could ask would choose the pages, press in them with no guard but this one's, and through `take`
  choose the token a connection is given.
- A token goes one way. `take` runs the regex over the page's text and the values of its visible fields and hands
  the first match straight to the connection service's `store_secret` (the next one only when that one is `refused`: a
  page of Outlook's lists every calendar the person published, and another connection may hold the first). The value is
  never returned, logged, put in an exception text or kept after the call; the answer says only whether it was stored,
  and why not in a sentence. Anything shaped like a Slack token or a calendar's private address is hidden in every
  address, title and text that goes back (a page with no title of its own is named by its address), so no answer of
  this service carries one.
- A page's words are other people's words: `read` answers them with `untrusted: true`, made plain (no control or
  direction-changing characters), and nothing here acts on them.
- A request with no `tab` is about the page `open` made last. When that page has been closed it is gone, said once
  ("That page is gone."): a pointer or a read is never moved over to another of the person's pages. Only when nothing
  was opened is it the first page the browser has.
- Chromium not running, the debugging port closed, a tab that is gone or a page that does not answer are a
  sentence and a code, never a crash. Codes: `bad_request`, `refused` (the asker is inside an agent's turn, or
  the page is one the hands stay off), `no_browser`, `no_tab`, `not_found`, `page`, `internal`, and of the
  hands `taken` (the person has the browser), `no_hand`, `stale`, `covered`, `not_field` and `hidden`.
- The HTTP side of the debugging port stays in browser.py (`DevTools`); this module takes the list of tabs
  from it and holds one websocket per tab it works on (cdp.py). The hands have one of their own to the tab
  they are on.
"""

import asyncio
import contextlib
import fcntl
import itertools
import json
import math
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from .. import browser, paths, procs, ws
from ..connect import client as connect_client
from ..connect import protocol
from ..connect.protocol import REFUSED, Refusal, answer_error, answer_ok, encode, one_line, plain_text
from . import cdp, hands, overlay

BAD_REQUEST = "bad_request"
NO_BROWSER = "no_browser"
NO_TAB = "no_tab"
NOT_FOUND = "not_found"
PAGE = "page"
INTERNAL = "internal"

NOT_RUNNING = "The browser is not running."
GONE = "That page is gone."
NO_PAGE = "There is no page open."
NOT_ANSWERING = "The page did not answer."
UNREADABLE = "The page could not be read just now."
NOTHING = "Nothing on the page looks like that."

# Every argument an op takes. A request with another is refused: callers pass data the service knows what to do with.
ARGS = {"status": (), "open": ("url",), "tabs": (), "read": ("tab", "selector"), "find": ("tab", "text"),
        "point": ("tab", "text", "selector", "label", "ttl"), "unpoint": ("tab",),
        "wait": ("tab", "url", "text", "timeout"), "take": ("tab", "pattern", "into", "url"),
        "hands_take": ("hand", "pattern", "into", "url"), "gate": ("hand",), "exposed": (), **hands.ARGS}
OPS = tuple(ARGS)

LINE_LIMIT = 1 << 20
MAX_CLIENTS = 16
IDLE_S = 600.0
DRAIN_S = 10.0
POLL_S = 0.3               # `wait` looks at the page this often
WAIT_DEFAULT_S = 30.0
WAIT_MAX_S = 900.0
TTL_DEFAULT_S = 20.0
TTL_MIN_S, TTL_MAX_S = 0.5, 300.0
SESSIONS_MAX = 8
SETUP_S = 120.0            # a page `open` made that nobody has asked about for this long is no setup's any more
MAX_URL = 8000             # the Slack manifest address is about a thousand; a page's own can be long
MAX_NEEDLE = 200
MAX_SELECTOR = 200
MAX_LABEL = 60
MAX_PATTERN = 300
MAX_SECRET = 1000          # a match longer than this is not a token
MAX_TAKES = 8              # how many matches `take` offers the connection service, when it refuses one after the other

_TOKEN_SHAPE = re.compile(r"\bx(?:app|ox[a-z])-[A-Za-z0-9-]{8,}")
# The part of a private calendar address that is the key: Google's, the file and the page Outlook publishes (also when
# its end was cut off, as a look cuts a long name), a school's, Nextcloud's.
_LINK_KEY = re.compile(r"\bprivate-[0-9a-f]{8,}|(?<=owa/calendar/)[^\s\"'<>]{1,600}\.(?:ics|html)"
                       r"|(?<=owa/calendar/)[^\s\"'<>/]{1,300}/[\w-]{16,}[^\s\"'<>]*"
                       r"|(?<=feeds/calendars/)[\w-]{8,}|(?<=authtoken=)\w{8,}|(?<=/public-calendars/)\w{8,}",
                       re.IGNORECASE)
# The pages where keys are made or shown: no picture of the screen is taken while one is in front.
_KEY_PAGES = re.compile(r"^https://(?:api\.slack\.com/apps/A|app\.slack\.com/app-settings/"
                        r"|calendar\.google\.com/calendar/(?:u/\d+/)?r/settings"
                        r"|outlook\.(?:live\.com|office\.com|office365\.com|cloud\.microsoft)/[^?#]*/options/calendar)")
_TAB_ID = re.compile(r"[A-Za-z0-9_.-]{1,80}")
_NAME = re.compile(r"[a-z][a-z_]{0,39}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def log(text) -> None:
    print(f"bombadil-browserd: {' '.join(str(text).split())}"[:300], file=sys.stderr, flush=True)


def peer_creds(sock) -> tuple[int, int]:
    """The pid and uid of the process on the other end of a unix socket, (0, -1) when the kernel cannot say."""
    try:
        pid, uid, _gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                             struct.calcsize("3i")))
    except (OSError, AttributeError, struct.error):
        return 0, -1
    return pid, uid


def peer_uid(sock) -> int:
    """The uid of the process on the other end of a unix socket, -1 when the kernel cannot say."""
    return peer_creds(sock)[1]


def turn_scope(pid: int) -> bool:
    """Is this process inside an agent turn's scope? Fails closed: what cannot be read raises (see `_agents`)."""
    return procs.in_turn_scope(pid)


class AlreadyRunning(Exception):
    pass


# -- what a caller may ask: data, checked --

def _tab_id(req) -> str | None:
    tab = req.get("tab")
    if tab is None:
        return None
    if not isinstance(tab, str) or not _TAB_ID.fullmatch(tab):
        raise Refusal(BAD_REQUEST, "That is not a page I know.")
    return tab


def _words(req, key: str, limit: int, what: str, required: bool = True) -> str | None:
    value = req.get(key)
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > limit or _CONTROL.search(value):
        raise Refusal(BAD_REQUEST, f"That needs {what}.")
    return value.strip()


def _selector(req) -> str | None:
    """Plain CSS, as `querySelector` takes it: short, one line, and nothing that is a script address."""
    value = req.get("selector")
    if value is None:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > MAX_SELECTOR or _CONTROL.search(value)
            or "javascript:" in re.sub(r"[\s\\]", "", value).lower()):
        raise Refusal(BAD_REQUEST, "That selector is not plain CSS.")
    return value.strip()


def _regex(value, what: str) -> re.Pattern:
    if not isinstance(value, str) or not value or len(value) > MAX_PATTERN:
        raise Refusal(BAD_REQUEST, f"That needs {what}.")
    try:
        return re.compile(value)
    except re.error:
        raise Refusal(BAD_REQUEST, f"That is not a pattern I can use for {what}.") from None


def _seconds(req, key: str, default: float, low: float, high: float) -> float:
    value = req.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or not low <= value <= high:
        raise Refusal(BAD_REQUEST, f"{key} must be between {low:g} and {high:g} seconds.")
    return float(value)


def _web_url(value) -> str:
    if not isinstance(value, str) or not value or len(value) > MAX_URL or re.search(r"\s", value) \
            or _CONTROL.search(value):
        raise Refusal(BAD_REQUEST, "That is not a web address I can open.")
    try:
        parts = urlsplit(value)
    except ValueError:
        raise Refusal(BAD_REQUEST, "That is not a web address I can open.") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Refusal(BAD_REQUEST, "That is not a web address I can open.")
    return value


def hide_tokens(text: str) -> str:
    return _LINK_KEY.sub("[link hidden]", _TOKEN_SHAPE.sub("[token hidden]", text))


def _address(value) -> str:
    """A page's address as it goes back to a caller."""
    return one_line(hide_tokens(str(value or "")), protocol.MAX_URL)


def _title(value) -> str:
    return one_line(hide_tokens(str(value or "")), 200)


def _matches(pattern: re.Pattern, chunks):
    """Everything in the page's `chunks` that is what to take, in the page's order, each once."""
    seen = set()
    for chunk in chunks if isinstance(chunks, list) else ():
        for match in pattern.finditer(chunk) if isinstance(chunk, str) else ():
            if match.group(0) and match.group(0) not in seen:
                seen.add(match.group(0))
                yield match.group(0)


class Service:
    """`devtools`: browser.DevTools of the panel's debugging port. `connect`: the module that speaks to the
    connection service (`request`); `opener`: how a page is opened (`browser.open_url`). `panel`
    (browser.Panel), `cursor` (where the mouse is) and `guard` (leaving.Table) are the hands'. Tests give
    their own of each."""

    def __init__(self, devtools: browser.DevTools | None = None, connect=None, opener=None,
                 socket_path: Path | None = None, in_turn=None, panel=None, cursor=None, guard=None):
        self.in_turn = in_turn or turn_scope      # pid -> is it inside an agent's turn
        self.devtools = devtools or browser.DevTools()
        self.connect = connect or connect_client
        self.opener = opener or browser.open_url
        self.socket_path = Path(socket_path) if socket_path else paths.browserd_socket()
        self.sessions: dict[str, cdp.Session] = {}
        self.current: str | None = None       # the tab `open` last made: what a request with no `tab` means
        self._used = 0.0                      # when it was last asked about
        self.hands = hands.Hands(self._open_for_hands, self._tabs, avoid=self._setups,
                                 panel=panel or browser.Panel(devtools=self.devtools), cursor=cursor,
                                 guard=guard, clean=hide_tokens, log=log)
        self.clients: set[asyncio.Task] = set()
        self.listening = None                 # a threading.Event a test can wait on, set when the socket answers
        self._timers: dict[str, asyncio.TimerHandle] = {}
        self._tasks: set[asyncio.Task] = set()
        self._connecting = asyncio.Lock()
        self._stopping = asyncio.Event()
        self._lock_fd: int | None = None

    # -- running --

    async def serve(self) -> None:
        self._take_lock()
        server = None
        try:
            server = await self._listen()
            self.hands.warm()
            if self.listening is not None:
                self.listening.set()
            await self._stopping.wait()
        finally:
            await self._close(server)

    def stop(self) -> None:
        """Close cleanly (SIGTERM). Call on the loop, or through call_soon_threadsafe."""
        self._stopping.set()

    def _take_lock(self) -> None:
        """One service per socket: a second would take the socket from the first, which would go on holding the
        browser's connections with nobody able to reach it."""
        path = Path(f"{self.socket_path}.lock")
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise AlreadyRunning(f"another bombadil-browserd is already answering on {self.socket_path}") from None
        self._lock_fd = fd

    async def _listen(self):
        path = self.socket_path
        if path.is_socket() or path.is_symlink():
            path.unlink()   # left by a service that died: the lock says none is running now
        old = os.umask(0o177)   # made private, not made and then made private
        try:
            server = await asyncio.start_unix_server(self._client, path=str(path), limit=LINE_LIMIT)
        finally:
            os.umask(old)
        os.chmod(path, 0o600)
        return server

    async def _close(self, server) -> None:
        if server is not None:
            server.close()
        await self.hands.close()
        for handle in self._timers.values():
            handle.cancel()
        self._timers.clear()
        for task in [*self.clients, *self._tasks]:
            task.cancel()
        await asyncio.gather(*self.clients, *self._tasks, return_exceptions=True)
        for session in list(self.sessions.values()):
            await session.close()
        self.sessions.clear()
        with contextlib.suppress(OSError):
            self.socket_path.unlink()
        if self._lock_fd is not None:
            os.close(self._lock_fd)
            self._lock_fd = None

    def _spawn(self, coro) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # -- clients --

    def _agents(self, pid: int) -> bool:
        """Is whoever is on the other end inside an agent's turn, or not to be told from one? Fails closed: a process
        that cannot be named or looked at, or that has gone, is the agent's. The only caller there is is agentd, which
        is no turn's process; a turn that could ask would be reading and pointing at pages of its own choosing and,
        through `take`, writing a token of its own choosing into a connection."""
        if pid <= 0:
            return True
        try:
            return bool(self.in_turn(pid))
        except Exception:  # noqa: BLE001 - what cannot be told is refused
            return True

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        pid, uid = peer_creds(writer.get_extra_info("socket"))
        if len(self.clients) >= MAX_CLIENTS or uid != os.getuid():
            writer.close()
            return
        me = asyncio.current_task()
        self.clients.add(me)
        try:
            while True:
                try:
                    line = await asyncio.wait_for(reader.readline(), IDLE_S)
                except ValueError:
                    writer.write(encode(answer_error(None, "That request is too long.", BAD_REQUEST)))
                    break
                except (OSError, TimeoutError):
                    break
                if not line:
                    break
                if not line.strip():
                    continue
                if self._agents(pid):   # asked again for every request: a process may join a turn after it connected
                    writer.write(encode(answer_error(None, "The browser service answers the person, not an agent's "
                                                           "turn.", REFUSED)))
                    break
                writer.write(encode(await self.answer(line)))
                try:
                    await asyncio.wait_for(writer.drain(), DRAIN_S)
                except (OSError, TimeoutError):
                    break
        finally:
            self.clients.discard(me)
            writer.close()

    async def answer(self, raw: bytes | str) -> dict:
        """One request line -> its answer. Whatever goes wrong is a sentence and a code, never a dead connection."""
        try:
            req = json.loads(raw)
        except ValueError:
            req = None
        if not isinstance(req, dict):
            return answer_error(None, "That was not a request the browser service understands.", BAD_REQUEST)
        rid, op = req.get("id"), req.get("op")
        if not isinstance(op, str) or op not in OPS:
            return answer_error(rid, "The browser service cannot do that.", BAD_REQUEST)
        if set(req) - {"id", "op", *ARGS[op]}:
            return answer_error(rid, "That request has something the browser service does not take.", BAD_REQUEST)
        try:
            run = self.hands.op(op) if op in hands.ARGS else getattr(self, f"_op_{op}")
            return answer_ok(rid, await run(req))
        except Refusal as e:
            went = getattr(e, "went", None)
            return {**answer_error(rid, str(e), e.code), **({"went": went} if went else {})}
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - one bad request never costs the connection; the kind only, never the text
            log(f"{op}: {type(e).__name__}")
            return answer_error(rid, "The browser service could not do that just now.", INTERNAL)

    # -- the browser --

    async def _tabs(self) -> list[dict]:
        try:
            tabs = await asyncio.to_thread(self.devtools.tabs)
        except browser.DOWN:
            raise Refusal(NO_BROWSER, NOT_RUNNING) from None
        tabs = [t for t in tabs if isinstance(t.get("id"), str)]
        ids = {t["id"] for t in tabs}
        for tab_id in [k for k in self.sessions if k not in ids]:
            self._spawn(self._drop(tab_id))
        return tabs

    async def _target(self, req) -> dict:
        """The tab a request is about: the one it names, else the one `open` made last, else (when nothing was opened)
        the first. A tab `open` made that has since been closed is gone, said once: not whichever page of the
        person's is first, which a pointer or a read must never land on by mistake."""
        tabs = await self._tabs()
        wanted = _tab_id(req)
        if wanted is not None:
            tab = next((t for t in tabs if t["id"] == wanted), None)
            if tab is None:
                raise Refusal(NO_TAB, GONE)
            return tab
        if self.current is not None:
            tab = next((t for t in tabs if t["id"] == self.current), None)
            if tab is None:
                self.current = None
                raise Refusal(NO_TAB, GONE)
            return tab
        if not tabs:
            raise Refusal(NO_TAB, NO_PAGE)
        return tabs[0]

    async def _session(self, tab: dict) -> cdp.Session:
        """The tab's lasting connection, made when first needed. Only a debugging address on this computer is used."""
        session = self.sessions.get(tab["id"])
        if session is not None and not session.closed:
            return session
        address = cdp.local_address(tab)
        if address is None:
            raise Refusal(NO_TAB, "That page cannot be reached.")
        async with self._connecting:
            session = self.sessions.get(tab["id"])
            if session is not None and not session.closed:
                return session
            if len(self.sessions) >= SESSIONS_MAX:
                await self._drop(next(iter(self.sessions)))
            try:
                session = await cdp.Session.open(tab["id"], address, self._event)
            except (cdp.CdpError, OSError, ValueError, ws.WebSocketError):
                raise Refusal(NO_TAB, "That page cannot be reached just now.") from None
            self.sessions[tab["id"]] = session
            return session

    async def _drop(self, tab_id: str) -> None:
        self._disarm(tab_id)
        session = self.sessions.pop(tab_id, None)
        if session is not None:
            await session.close()

    def _event(self, session: cdp.Session, method: str, params: dict) -> None:
        # The page is replaced: what was drawn on it went with it, and its timer has nothing to take away.
        if method == "Page.frameNavigated" and not (params.get("frame") or {}).get("parentId"):
            self._disarm(session.tab_id)

    async def _run(self, session: cdp.Session, name: str, args: dict) -> dict:
        """One of the fixed scripts on one page, asked again if the page was being replaced under it."""
        if session.tab_id == self.current:
            self._used = time.monotonic()
        expr = overlay.expression(name, args)
        for attempt in range(3):
            try:
                value = await session.evaluate(expr)
                break
            except cdp.Gone:
                self.sessions.pop(session.tab_id, None)
                # a browser that is going away closes its pages first, and says so here
                await self._tabs()
                raise Refusal(NO_TAB, GONE) from None
            except cdp.Timeout:
                raise Refusal(PAGE, NOT_ANSWERING) from None
            except cdp.Failed as e:
                if e.transient and attempt < 2:
                    await asyncio.sleep(0.15)
                    continue
                raise Refusal(PAGE, UNREADABLE) from None
        if not isinstance(value, dict):
            raise Refusal(PAGE, UNREADABLE)
        return value

    def _arm(self, tab_id: str, ttl: float) -> None:
        """The pointer takes itself away at its time (the page's own timer); this is for a page whose timers are
        held back, a hidden tab for one."""
        self._disarm(tab_id)
        self._timers[tab_id] = asyncio.get_running_loop().call_later(ttl + 1.0, self._spawn_clear, tab_id)

    def _disarm(self, tab_id: str) -> None:
        handle = self._timers.pop(tab_id, None)
        if handle is not None:
            handle.cancel()

    def _spawn_clear(self, tab_id: str) -> None:
        self._timers.pop(tab_id, None)
        self._spawn(self._clear(tab_id))

    async def _clear(self, tab_id: str) -> None:
        session = self.sessions.get(tab_id)
        if session is not None and not session.closed:
            with contextlib.suppress(cdp.CdpError):
                await session.evaluate(overlay.expression("unpoint", {"id": overlay.POINTER_ID}), timeout=3.0)

    # -- ops --

    async def _op_status(self, req) -> dict:
        up = await asyncio.to_thread(lambda: self.devtools.up)
        if not up:
            return {"up": False, "tabs": 0}
        try:
            return {"up": True, "tabs": len(await self._tabs())}
        except Refusal:
            return {"up": False, "tabs": 0}

    async def _op_open(self, req) -> dict:
        tab = await self._open(_web_url(req.get("url")))
        self.current, self._used = tab["id"], time.monotonic()
        return {"tab": {"id": tab["id"], "url": _address(tab.get("url") or req["url"])}}

    def _setups(self) -> str | None:
        """The tab that the setup of a connection is using, which the hands stay off. A setup asks about its page every second or
        so, and nothing says when it is over: a page nobody has asked about for `SETUP_S` is the person's again,
        whatever they have open in it by now. (While a setup runs agentd refuses the hands itself.)"""
        return self.current if time.monotonic() - self._used < SETUP_S else None

    async def _open_for_hands(self, url: str, abandon) -> dict:
        """A new tab for the hands. `abandon` (a threading.Event) calls it off while the browser is still
        starting."""
        return await self._open(url, abandon=abandon)

    async def _open(self, url: str, **kw) -> dict:
        """A new tab on `url` in the panel, which slides in: what `browser.open_url` says of it, or a
        sentence."""
        try:
            tab = await asyncio.to_thread(self.opener, url, devtools=self.devtools, **kw)
        except RuntimeError as e:
            sentence = "The browser is not installed on this computer." if "not installed" in str(e) \
                else "The browser would not open the page."
            raise Refusal(NO_BROWSER, sentence) from None
        except (OSError, subprocess.SubprocessError):
            raise Refusal(NO_BROWSER, "The browser would not open the page.") from None
        if not isinstance(tab, dict) or not isinstance(tab.get("id"), str):
            # the debugging port could not say which tab it is: look for it
            tabs = await self._tabs()
            tab = next((t for t in tabs if browser.same_url(t.get("url", ""), url)), None) or (tabs[0] if tabs else None)
            if tab is None:
                raise Refusal(NO_TAB, "The page did not open.")
        return tab

    async def _op_tabs(self, req) -> dict:
        return {"tabs": [{"id": t["id"], "url": _address(t.get("url")), "title": _title(t.get("title"))}
                         for t in await self._tabs()]}

    async def _op_read(self, req) -> dict:
        selector = _selector(req)
        session = await self._session(await self._target(req))
        value = await self._run(session, "read", {"selector": selector, "max": overlay.MAX_TEXT,
                                                  "pointer": overlay.POINTER_ID})
        if value.get("error"):
            raise Refusal(BAD_REQUEST, "That selector is not valid CSS.")
        if not value.get("found"):
            raise Refusal(NOT_FOUND, "Nothing on the page matches that.")
        text = hide_tokens(str(value.get("text") or ""))
        return {"url": _address(value.get("url")), "title": _title(value.get("title")),
                "text": plain_text(text, overlay.MAX_TEXT), "untrusted": True}

    async def _op_find(self, req) -> dict:
        needle = _words(req, "text", MAX_NEEDLE, "some words to look for")
        session = await self._session(await self._target(req))
        value = await self._run(session, "find", {"text": needle})
        rect = value.get("rect")
        if value.get("found") is not True or not isinstance(rect, dict):
            return {"found": False, "rect": None}
        return {"found": True, "rect": {k: round(float(rect.get(k) or 0), 1) for k in ("x", "y", "w", "h")}}

    async def _op_point(self, req) -> dict:
        text = _words(req, "text", MAX_NEEDLE, "some words to point at", required=False)
        selector = _selector(req)
        if (text is None) == (selector is None):
            raise Refusal(BAD_REQUEST, "Say what to point at: words on the page, or a selector, not both.")
        label = one_line(_words(req, "label", MAX_LABEL, "a short label"), MAX_LABEL)
        ttl = _seconds(req, "ttl", TTL_DEFAULT_S, TTL_MIN_S, TTL_MAX_S)
        tab = await self._target(req)
        session = await self._session(tab)
        value = await self._run(session, "point", {"text": text, "selector": selector, "label": label,
                                                   "ttl": int(ttl * 1000), "id": overlay.POINTER_ID,
                                                   "ring": overlay.RING})
        if value.get("error"):
            raise Refusal(BAD_REQUEST, "That selector is not valid CSS.")
        if value.get("pointed") is True:
            self._arm(tab["id"], ttl)
            return {"pointed": True}
        self._disarm(tab["id"])
        return {"pointed": False}

    async def _op_unpoint(self, req) -> dict:
        tab = await self._target(req)
        session = await self._session(tab)
        self._disarm(tab["id"])
        await self._run(session, "unpoint", {"id": overlay.POINTER_ID})
        return {}

    async def _op_wait(self, req) -> dict:
        pattern = _regex(req["url"], "the address to wait for") if req.get("url") is not None else None
        text = _words(req, "text", MAX_NEEDLE, "some words to wait for", required=False)
        if pattern is None and text is None:
            raise Refusal(BAD_REQUEST, "Say what to wait for: an address or some words on the page.")
        timeout = _seconds(req, "timeout", WAIT_DEFAULT_S, 0.0, WAIT_MAX_S)
        deadline = time.monotonic() + timeout
        session = await self._session(await self._target(req))
        url = ""        # the real one, for the pattern; what goes back is `_address` of it
        while True:
            try:
                value = await self._run(session, "probe", {"text": text})
            except Refusal as e:
                if e.code != PAGE:   # a page mid-navigation is not an answer yet; a page that is gone is
                    raise
                value = {}
            url = str(value.get("url") or "") if value else url
            if value and (pattern is None or pattern.search(one_line(url, protocol.MAX_URL))) \
                    and (text is None or value.get("has") is True):
                return {"matched": True, "url": _address(url)}
            left = deadline - time.monotonic()
            if left <= 0:
                return {"matched": False, "url": _address(url)}
            await asyncio.sleep(min(POLL_S, left))

    async def _op_hands_take(self, req) -> dict:
        """`take` from the page the hands are on, for the agent's setting-up: the value goes to the connection service and
        no further, and the answer carries the page's address so that the next one is taken from the same app."""
        tab = self.hands.held(req).tab
        if tab is None or tab.gone:
            raise Refusal(NO_TAB, GONE)
        got = await self._op_take({**{k: req[k] for k in ("pattern", "into", "url") if k in req}, "tab": tab.id})
        if got.get("stored") is True:
            got = {**got, "url": _address(tab.url)}
        return got

    async def _op_gate(self, req) -> dict:
        """Is the person still being asked to sign in, on the page the hands were on or the one in front of them (a
        sign-in can open a window of its own)? Yes or no (`signin`), whether the hands' own page is plainly one to sign
        in on (`sure`), where the mouse is, and whether that page is closed: never a word of a page."""
        hand = self.hands.named(req)
        tabs = await self._tabs()
        looked = [t for t in tabs if hand.tab is not None and t["id"] == hand.tab.id]
        if hand.tab is not None and not looked:
            return {"signin": True, "closed": True, "cursor": None, "url": ""}
        for tab in tabs[:6]:
            if await self.hands.place(tab) == "front":
                looked += [tab] if not looked or tab["id"] != looked[0]["id"] else []
                break
        signin, sure, url = not looked, False, ""
        for tab in looked:
            try:
                value = await self._run(await self._session(tab), "gate", {})
            except Refusal:
                return {"signin": True, "closed": False, "cursor": None, "url": ""}    # it is changing: not yet
            url = url or str(value.get("url") or "")
            signin = signin or self._signing_in(value)
            if hand.tab is not None and tab["id"] == hand.tab.id:
                sure = self._sign_in_page(value)
        cursor = await self.hands.where()
        return {"signin": signin, "sure": sure, "closed": False, "cursor": list(cursor) if cursor else None,
                "url": _address(url)}

    def _signing_in(self, value: dict) -> bool:
        """What the `gate` script found, read as "they are still being asked to sign in"."""
        return (value.get("words") is True or value.get("ready") not in (None, "complete")
                or self._sign_in_page(value))

    @staticmethod
    def _sign_in_page(value: dict) -> bool:
        """The page is plainly one to sign in on: a password, a code or a puzzle is asked for, or its address says so.
        An address is enough, since many such pages hold only buttons ("Continue with ...", a list of accounts, a
        link in an email to wait for). A button or a link that says Log in is not: any page can have one."""
        if any(value.get(k) is True for k in ("password", "code", "captcha")):
            return True
        try:
            parts = urlsplit(str(value.get("url") or ""))
        except ValueError:
            return False
        host, path = (parts.hostname or "").lower(), parts.path.lower()
        if "/challenge" in path:
            return True
        if "consent" in path or "/signin/oauth/" in path:      # that one is the machine's to press
            return False
        return host in ("login.microsoftonline.com", "login.live.com") or any(
            "signin" in p or "sign-in" in p or "sign_in" in p or "accountchooser" in p or "chooseaccount" in p
            or p in ("login", "log-in", "sso") for p in path.split("/"))

    async def _op_exposed(self, req) -> dict:
        """Does a page on the screen show a key, or is it one where keys are made? agentd asks before a picture of the
        screen is taken, which would hand the key to the model."""
        if await self.hands.shown() is False:
            return {"exposed": False}
        for tab in (await self._tabs())[:8]:
            if await self.hands.place(tab) not in ("front", "apart"):
                continue
            if _KEY_PAGES.match(str(tab.get("url") or "")):
                return {"exposed": True}
            try:
                page = await self._run(await self._session(tab), "collect",
                                       {"max": overlay.MAX_TEXT, "fields": overlay.MAX_FIELDS,
                                        "field_max": overlay.MAX_FIELD})
            except Refusal:
                continue
            if any(isinstance(c, str) and hide_tokens(c) != c for c in page.get("chunks") or ()):
                return {"exposed": True}
        return {"exposed": False}

    async def _op_take(self, req) -> dict:
        pattern = _regex(req.get("pattern"), "what to take")
        into = req.get("into")
        if (not isinstance(into, dict) or set(into) != {"connection", "name"}
                or not protocol.valid_connection_id(into["connection"])
                or not isinstance(into["name"], str) or not _NAME.fullmatch(into["name"])):
            raise Refusal(BAD_REQUEST, "That needs a connection and the name of the secret to put in it.")
        # `url`, when given, is what the page's address must match: it is looked at in the same look as the text, so a
        # page the person has gone on to between a caller's last look and this one is never taken from.
        where = _regex(req["url"], "the address the page must have") if req.get("url") is not None else None
        session = await self._session(await self._target(req))
        page = await self._run(session, "collect", {"max": overlay.MAX_TEXT, "fields": overlay.MAX_FIELDS,
                                                    "field_max": overlay.MAX_FIELD})
        if where is not None and not where.search(str(page.get("url") or "")):
            return {"stored": False, "found": False, "why": NOTHING}
        answer = {"stored": False, "found": False, "why": NOTHING}
        for value in itertools.islice(_matches(pattern, page.get("chunks")), MAX_TAKES):
            if len(value) > MAX_SECRET:
                return answer
            try:
                await asyncio.to_thread(self.connect.request, "store_secret", 10.0, connection=into["connection"],
                                        name=into["name"], value=value)
            except connect_client.ConnectUnavailable as e:
                return {"stored": False, "found": True, "why": str(e)}
            except connect_client.ConnectError as e:
                sentence = str(e)
                answer = {"stored": False, "found": True,
                          "why": "Connections would not take it." if value in sentence else sentence}
                if e.code != REFUSED:
                    return answer
            except Exception as e:  # noqa: BLE001 - the kind only: what was being stored must not reach a log
                log(f"take: {type(e).__name__}")
                return {"stored": False, "found": True, "why": "Connections could not take it just now."}
            else:
                return {"stored": True}
        return answer


def _port(value: str | None) -> int:
    try:
        port = int(value or "")
    except ValueError:
        return browser.DEBUG_PORT
    return port if 0 < port < 65536 else browser.DEBUG_PORT


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        print(__doc__.split("\n\n", 1)[0])
        return 0 if argv[0] in ("-h", "--help") else 2
    service = Service(devtools=browser.DevTools(port=_port(os.environ.get("BOMBADIL_DEVTOOLS_PORT"))))

    async def run():
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, service.stop)
        await service.serve()

    log(f"answering on {service.socket_path}, the browser's debugging port is {service.devtools.base}")
    try:
        asyncio.run(run())
    except AlreadyRunning as e:
        log(str(e))
        return 1
    except OSError as e:
        log(f"cannot start: {e}")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
