"""The browser hands: the machine clicks, types and scrolls in the browser panel while the person watches, and
lets go the moment they reach for it (docs/CONNECT.md, "The browser hands").

`Hands` answers the `hands_*` ops of browserd.sock (service.py) and holds at most one `Hand`: the hands of one
turn, named by agentd. A `Hand` is on one tab at a time (handtab.py), draws the frame and the pointer there
(handpage.py), gives the model a look at the page with a name for each thing on it (look.py), and does one act
at a time. Its state (`state()`) says who holds the browser, what the machine is doing, which button waits for
the person, and where the person went while they had it.

Why it is shaped this way:

- The person always wins. An unmarked press, key or turn of the wheel in the page takes the browser at once,
  and a mouse that has really moved does too: the act that is running is stopped where it is, whatever it was
  in the middle of, and nothing more is done with this hand. A page that slides in under a resting mouse makes
  moves of its own, so a move counts only when the compositor's cursor has gone `MOVE_PX` from where it was
  (when Hyprland does not say, the page's own numbers have to do), and not in the first moments after the panel
  or a tab came to the front.
- Nothing of the machine's goes out while it is not known whose a move was (`_sure`, which HandTab asks before
  every input). A compositor that is slow to answer holds the press back; it never lets it through.
- An act that was stopped after its press, key or words had gone out says so (`went`), or it would be done
  again.
- The machine shows what it does before it does it. The pointer glides, waits a moment, and presses where it
  is seen to be. `doing` is set as the glide starts, so the line above the pill says it in time.
- A button that reaches other people is not pressed. What is under the point is looked up and judged
  (leaving.py) before the glide and again right before the press, because a page can change in between. The
  pointer stays on it, labelled "Yours: Send"; the person's own press on it is noticed and lets it go.
  When the button goes without a press on it (sent with a key, or discarded), nobody knows which it was, and
  that is what is said.
- A sign-in, a code, a puzzle, a card, a file and a question the page asks are the person's: the hand goes
  over.
- What the person did is told as pages and the names of what they pressed. Nothing that was typed is ever in
  it, by either of them, nor in a log or an error; a password's box is not even read.
- The person's own tabs are theirs. The hands open pages in a tab of their own, may work in the tab in front
  of the person when asked about "this page", and never take that one to another address. The tab in which a
  connection is being set up is not touched at all, and a video call's own window is never "this page".
- It ends. A hand nobody asks about for `LEASE_S` is a hand whose agentd has died, one the person has had for
  `WHEEL_S` has been forgotten, and the end of a hand takes everything of ours off the page.
"""

import asyncio
import contextlib
import json
import random
import re
import threading
import time
from urllib.parse import urlsplit, urlunsplit

from .. import browser, calls, hypr, ws
from ..connect.protocol import MAX_URL, REFUSED, Refusal, one_line, plain_text
from . import cdp, handpage, leaving, look
from .handtab import Asked, Covered, El, HandTab, Spot, Stale

BAD_REQUEST = "bad_request"
NO_TAB = "no_tab"
NOT_FOUND = "not_found"
PAGE = "page"
TAKEN = "taken"
NO_HAND = "no_hand"
STALE = "stale"
COVERED = "covered"
NOT_FIELD = "not_field"
HIDDEN = "hidden"

ACT_S = 40.0                # one act, the wait for the one before it included
LEASE_S = 45.0              # a hand nobody asked about for this long is over: agentd asks every 20 s
WHEEL_S = 1800.0            # and one the person has had for this long
MOVE_PX = 8                 # a mouse moved this far is a hand on it; less is a bumped table
GRACE_S = 1.2               # moves do not count for this long after the panel slid in or a tab came up
WHEEL_GRACE_S = 0.3         # nor does the end of a flick on a touchpad
SURE_S = 1.5                # the compositor has this long to say whether a mouse that seems to have moved has
FLICK_S = 0.06              # and without one, a mouse that has begun to move shows in this time how far it goes
BACK_S = 3.0                # a page may go back by itself this long after a press of the machine's
GLIDE_S = 0.35
DWELL_S = 0.18              # the pointer is seen to be there before it presses
STILL_DWELL_S = 0.4         # with no glide to follow it is there a little longer
LABEL_S = 1.4               # the label stays this long after the act
ALERT_S = 1.2               # an alert is on the screen this long before it is put away
CHUNK_S = 0.035             # between two pieces of what is typed
CHUNKS_MAX = 60             # so the longest text takes about two seconds
WATCH_MAX_S = 30.0
WROTE_S = 1800.0            # what a hand wrote in a page may still be unsent for this long
OPENING_S = 3.0             # a new tab is in the browser's list within this
SLOW_S = 4.0                # a page that does not say where it is gets this long the second time

MAX_TYPED = 20_000
MAX_READ = 20_000
MAX_PAGE = 2_000_000
MAX_NAME = 80
MAX_LABEL = 40
MAX_FIND = 200
MAX_DID = 12
MAX_BOXES = 8               # the boxes of a page that are remembered to have been written in
MAX_PAGES = 20              # and the pages
KEEP_EVERY_S = 30.0         # the overlay is told this often that somebody is still there

# key -> (key, code, number, text, modifiers), as a keyboard would send it
KEYS = {"Enter": ("Enter", "Enter", 13, "\r", 0), "Tab": ("Tab", "Tab", 9, "", 0),
        "Shift+Tab": ("Tab", "Tab", 9, "", 8), "Escape": ("Escape", "Escape", 27, "", 0),
        "Space": (" ", "Space", 32, " ", 0), "ArrowUp": ("ArrowUp", "ArrowUp", 38, "", 0),
        "ArrowDown": ("ArrowDown", "ArrowDown", 40, "", 0),
        "ArrowLeft": ("ArrowLeft", "ArrowLeft", 37, "", 0),
        "ArrowRight": ("ArrowRight", "ArrowRight", 39, "", 0), "PageUp": ("PageUp", "PageUp", 33, "", 0),
        "PageDown": ("PageDown", "PageDown", 34, "", 0), "Home": ("Home", "Home", 36, "", 0),
        "End": ("End", "End", 35, "", 0), "Backspace": ("Backspace", "Backspace", 8, "", 0),
        "Delete": ("Delete", "Delete", 46, "", 0)}
# in a list of choices and on a radio button each of these chooses another one at once
CHOOSE = ("ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End")
PLACES = ("down", "up", "top", "bottom")
WHYS = ("signin", "code", "puzzle", "pay", "asked")
# the pointer waits on the button; any other stop hands the browser over
STAYS = ("leaving", "unreadable")

ARGS = {"hands_begin": ("hand", "still"), "hands_open": ("hand", "url", "trusted"),
        "hands_setup": ("hand", "setup"), "hands_look": ("hand", "find"),
        "hands_click": ("hand", "ref"), "hands_type": ("hand", "ref", "text", "add", "enter"),
        "hands_key": ("hand", "key"), "hands_scroll": ("hand", "to", "ref"), "hands_read": ("hand", "start"),
        "hands_over": ("hand", "why"), "hands_watch": ("hand", "seen", "timeout"), "hands_end": ("hand",)}

GONE = "That page is gone."
NO_PAGE = "There is no page open."
IS_TAKEN = "The person has the browser."
IS_GONE = "Those hands are not on the browser any more."
IS_HIDDEN = "The browser panel was put away."
SETUP_FILLED = ("That box comes filled in while you set this up, so nothing is typed into it. Leave it as it is; if it "
                "was changed, call connect_start again to have it as it opened.")
IS_STALE = "That is from an earlier look at the page. Look again."
IS_OTHER = "That is something else now. Look again."
IS_COVERED = "Something else on the page covers that."
IS_NOT_FIELD = "That is not a box to type in."
IS_SHUT = "That box takes no typing just now."
NOT_ANSWERING = "The page did not answer."
UNREADABLE = "The page could not be read just now."
NOT_OPENED = "That page did not open."
NOT_ERASED = "That key works only in a box to write in. To remove something else, use the page's own button."
CHOOSES = "That key chooses at once there. Click the choice you want, or type its words into the list."
NOBODYS = "Nothing in that box has the keyboard. Click the button you mean."
SPEAKS = "That page does not answer. It may be showing a message that waits for the user."
MOVED_ON = "The page went on to something else while it was typed in. Look again."
KEYS_MOVED = "The page went on to something else, so the key was not pressed. Look again."
FIDGETS = "The mouse did not keep still, so nothing was pressed. Try again."
RESTLESS = "The page did not keep still, so nothing was pressed. Look again."
CONNECTS = "Something is being connected in that page, so the hands stay off it."
DEAF = ("That page keeps the mouse to itself, so the hands would not notice the user reaching for it, and they stay "
        "off it.")
THIS_BUTTON = "this button"

_HAND = re.compile(r"[a-f0-9]{8,64}")
_REF = re.compile(r"e[1-9][0-9]{0,8}")
_SERVICE = re.compile(r"[a-z][a-z-]{0,39}")
_NOT_TYPED = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TARGET = ("host", "lang", "role", "name", "above", "tag", "input_type", "autocomplete", "ident", "href",
           "submit", "form", "form_method", "form_password", "form_button", "form_writes", "beside", "beyond",
           "deed", "popup", "dialog", "near", "asks", "editable", "multiline", "shown")


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def bare(url: str) -> str:
    """An address without what comes after "?" and "#", which can hold anything."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return ""
    where = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    with contextlib.suppress(ValueError):
        where += f":{parts.port}" if parts.port else ""
    # nor a name and password
    return one_line(urlunsplit((parts.scheme, where, parts.path, "", "")), MAX_URL)


def cursor(hyprland: hypr.Hyprland) -> tuple[int, int] | None:
    """Where the compositor says the mouse is, None when there is none to say."""
    if not hyprland.available:
        return None
    try:
        at = json.loads(hyprland.request("j/cursorpos", 1.0))
        return int(at["x"]), int(at["y"])
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        return None


class Hand:
    """The hands of one turn. Made by `Hands.begin`; `end()` takes them off the browser for good."""
    _before: tuple[str, ...] = ()           # the boxes of this page where hands before these wrote words to somebody
    setup: tuple[str, ...] = ()             # the connections being set up, whose presses the guard eases
    from_setup = False                      # the way to this page is the machine's own (leaving.Target.own_way)

    def __init__(self, name: str, still: bool, hands: "Hands", guard):
        self.name, self.still, self.hands, self.guard = name, still, hands, guard
        # exact in the 32 bits a pressure has, and tiny
        self.mark = random.randrange(1, 1 << 20) / (1 << 26)
        self.seq = 1
        self.holder, self.why = "machine", None
        self.doing: dict | None = None
        self.wants: str | None = None
        self.did: list[dict] = []
        self.ended = False
        self.tab: HandTab | None = None
        self.refs = look.Refs()
        self.typed = False                  # wrote words in a box of this page that is no search
        self._back: list[tuple[str, bool]] = []     # the tabs a page of ours came from, the last one last
        self.went: dict | None = None       # what the act that runs has already done, for when it is stopped
        self._wanted: dict | None = None    # the button that waits: its element, and what had been done by then
        self._at: dict | None = None        # where the pointer is
        self._alert = ""
        self._alerts = 0
        self._lock = asyncio.Lock()
        self._work: asyncio.Task | None = None
        self._rest: asyncio.Task | None = None
        self._news = asyncio.Event()
        self._base: tuple[int, int] | None = None       # the compositor's cursor when the act began
        self._spread: list[float] | None = None         # the page's own numbers since: the box round every move
        self._moves, self._moved_at = 0, -1e9
        self._confirming: asyncio.Task | None = None
        self._more = self._rebasing = False
        self._quiet_until = self._wheel_until = 0.0
        self._inputs = 0                    # how often the machine has pressed, typed or turned the wheel
        self._put = False                   # it has in the act that runs, or did in the last one
        self._acted = -1e9                  # when the last act that did ended
        self._unseen = False                # another tab has come in front of the page
        self._hears: set[tuple[str | None, str]] = set()    # the frames where a mouse is known to be heard
        self._page = ""                     # the last page noted in `did`, so that it is there once
        self._kept = self._now()
        self._asked = self._now()
        self._lease = asyncio.get_running_loop().call_later(LEASE_S, self._look_at_lease)
        self._wheel: asyncio.TimerHandle | None = None
        self._leaving: asyncio.Task | None = None

    @staticmethod
    def _now() -> float:
        return asyncio.get_running_loop().time()

    # -- the state --

    def state(self) -> dict:
        tab = self.tab
        return {"seq": self.seq, "holder": self.holder, "why": self.why,
                "doing": dict(self.doing) if self.doing else None, "wants": self.wants,
                "page": None if tab is None or tab.gone else self._where(),
                "did": [dict(d) for d in self.did], "untrusted": True}

    def _where(self) -> dict:
        url = self.hands.clean(self.tab.url)
        return {"url": one_line(url, MAX_URL), "title": one_line(self.hands.clean(self.tab.title), 200),
                "host": one_line(host_of(url), 200)}

    def _changed(self) -> None:
        self.seq += 1
        news, self._news = self._news, asyncio.Event()
        news.set()

    async def watch(self, seen: int, timeout: float) -> dict:
        until = self._now() + timeout
        while self.seq == seen and not self.ended:
            left = until - self._now()
            if left <= 0:
                break
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._news.wait(), left)
        return self.state()

    def _do(self, verb: str, name: str = "", host: str | None = None) -> None:
        self.doing = {"verb": verb, "name": one_line(self.hands.clean(name), MAX_NAME),
                      "host": host if host is not None
                      else one_line(host_of(self.tab.url) if self.tab else "", 200)}
        self._changed()

    # -- who holds it --

    def take(self, why: str) -> None:
        """The person has the browser from here on: whatever was being done stops where it is."""
        if self.ended:
            return
        first = self.holder != "person"
        self.holder, self.why, self.doing = "person", why, None
        self._changed()
        if not first:
            return
        for task in (self._work, self._rest):
            if task is not None and task is not asyncio.current_task():
                task.cancel()
        if self.tab is not None:
            self._page = bare(self.tab.url)
        self._wheel = asyncio.get_running_loop().call_later(WHEEL_S, lambda: self.hands.spawn(self.end()))
        self.hands.spawn(self._let_go())

    async def _let_go(self) -> None:
        """The frame fades, the pointer with it unless it waits on a button for the person."""
        tab = self.tab
        if tab is None or tab.gone:
            return
        with contextlib.suppress(cdp.CdpError, Asked):
            await tab.run("letgo", {"pointer": self._wanted is not None})
        await tab.hush()
        await tab.choosers(False)
        if self._wanted is not None:
            await self._to_wanted()

    async def end(self) -> None:
        """Everything of ours leaves the page, and the hand is over. Whoever asks for it again waits for the
        same."""
        if not self.ended:
            self.ended = True
            self.holder, self.doing, self.wants, self._wanted = "nobody", None, None, None
            self._changed()
            for timer in (self._lease, self._wheel):
                if timer is not None:
                    timer.cancel()
            self._leaving = self.hands.spawn(self._leave())
        await asyncio.shield(self._leaving)         # (done to its end also when the one who asked has gone)

    async def _leave(self) -> None:
        busy = [t for t in (self._work, self._rest) if t is not None]
        for task in busy:
            task.cancel()
        if busy:
            await asyncio.wait(busy, timeout=2.0)
        if self.tab is not None and self.tab.dialog and not self.tab.gone:
            self.hands.spawn(self.tab.close_later(handpage.KEEP_S))
        elif self.tab is not None:
            await self.tab.close()

    def touch(self) -> None:
        """Somebody asked about this hand."""
        self._asked = self._now()
        tab = self.tab
        shown = self.holder == "machine" or self._wanted is not None
        if shown and tab is not None and not tab.gone and self._asked - self._kept > KEEP_EVERY_S:
            self._kept = self._asked
            self.hands.spawn(self._quietly(tab.run("keep", {"ms": int(handpage.KEEP_S * 1000)})))

    def _look_at_lease(self) -> None:
        left = self._asked + LEASE_S - self._now()
        if self._work is not None:
            left = max(left, 1.0)       # an act still running was asked for
        if left > 0:
            self._lease = asyncio.get_running_loop().call_later(left, self._look_at_lease)
        else:
            self.hands.spawn(self.end())

    @staticmethod
    async def _quietly(coro) -> None:
        with contextlib.suppress(cdp.CdpError, Asked, Stale, Covered):
            await coro

    # -- what is heard from the page --

    def told(self, tab: HandTab, what: str, data) -> None:
        """What happened on a tab. Called from the connection's reader: it must be quick and must not
        raise."""
        if tab is not self.tab or self.ended:
            return
        if what == "heard":
            self._heard(data)
        elif what == "left":
            self.refs.drop(data)
            self._hears = {h for h in self._hears if data not in (None, h[1])}
            if self._wanted is not None and data in (None, self._wanted["el"].frame):
                self._vanished()
            elif self._wanted is not None and self._wanted["el"].frame != tab.main:
                self.hands.spawn(self._still_waits())
        elif what == "leaving":
            self._leaves(data)
        elif what == "navigated":
            self._went(tab, data)
        elif what == "kin":
            if self.holder == "person":
                self._note_page(data["url"], data["tab"])
        elif what == "gone":
            if self._work is None:      # (an act finds out for itself: a window can close itself)
                self._closed()
        elif what == "dialog":
            if self._work is None and self.holder == "machine" and (tab.dialog or {}).get("type") != "alert":
                self.take("dialog")
        elif what == "answered" and self.holder == "person":
            self.hands.spawn(self._let_go())        # nothing could be taken off the page while it was asking

    def _closed(self) -> None:
        if self.holder == "person":
            self._vanished()
        elif self.wants is not None:        # (nobody touched the page, so nobody sent anything)
            self._unwant()
        self.take("closed")

    def _heard(self, m: dict) -> None:
        kind = m.get("k")
        if kind == "wanted":
            self._pressed()
            return
        if kind == "gone":
            self._vanished()
            return
        if kind == "back":
            if self._wanted is not None:
                self.hands.spawn(self._again())
            return
        if kind == "scroll":
            if self._wanted is not None and self._work is None:
                self.hands.spawn(self._to_wanted())
            return
        now = self._now()
        if kind in ("press", "key", "touch"):
            if self.holder != "person":
                self.take("took")
            if kind == "press":
                self._note_click(m.get("what"))
        elif self.holder == "person":
            return
        elif kind == "went":        # Back or Forward in the browser's own bar
            self._leaves({"asked": False, "back": False})
        elif kind == "wheel":
            if now >= self._wheel_until:
                self.take("took")
        elif kind == "move":
            self._moved(m.get("x"), m.get("y"), now)
        elif kind == "seen":
            self._unseen = m.get("hidden") is True
            if self._unseen and self._work is None:
                self.hands.spawn(self._out_of_sight())

    def _moved(self, x, y, now: float) -> None:
        if now < self._quiet_until:         # the panel or the tab moved, or the person has not looked up yet
            self._spread = None
            if not self._rebasing:
                self._rebasing = True
                self.hands.spawn(self._rebase())
            return
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            a, b, c, d = self._spread or (x, y, x, y)
            self._spread = [min(a, x), min(b, y), max(c, x), max(d, y)]
        elif self._base is None:
            return
        self._moves, self._moved_at = self._moves + 1, now
        if self._base is not None:
            self._more = True
            if self._confirming is None:
                self._confirming = self.hands.spawn(self._confirm())
        elif self._strayed():
            self.take("took")

    def _strayed(self) -> bool:
        """The page's own numbers: were two of the moves it saw since the act began far enough apart?"""
        s = self._spread
        return s is not None and max(s[2] - s[0], s[3] - s[1]) >= MOVE_PX

    def _is_moved(self, now: tuple[int, int] | None, base: tuple[int, int] | None) -> bool:
        """The page saw the mouse move: did the mouse, or only the page under it? The compositor knows. When it
        does not say, the page's numbers have to do: a move that nobody could look up is not forgotten."""
        if now is None or base is None:
            return self._strayed()
        return max(abs(now[0] - base[0]), abs(now[1] - base[1])) >= MOVE_PX

    async def _confirm(self) -> None:
        """One look at a time, and none when nothing moves."""
        try:
            while self._more and self.holder == "machine" and not self.ended:
                self._more = False
                base = self._base           # (a new one may be taken while the compositor is asked)
                now = await self.hands.where()
                if self.holder != "machine" or self.ended:
                    return
                if self._is_moved(now, base):
                    self.take("took")
        finally:
            self._confirming = None

    async def _rebase(self) -> None:
        try:
            await asyncio.sleep(max(0.0, self._quiet_until - self._now()))
            self._base = None               # (where the mouse was before all that says nothing now)
            await self._baseline()
        finally:
            self._rebasing = False

    async def _baseline(self) -> None:
        """Where the mouse is as something begins. When it moves over the page while the compositor is asked, the
        answer is no place it rests at: that is a move like any other."""
        base, moves, self._spread = self._base, self._moves, None
        now = await self.hands.where()
        if self._moves != moves and self.holder == "machine" and not self.ended and self._is_moved(now, base):
            self.take("took")
        self._base = now

    def _panel_moved(self) -> None:
        now = self._now()
        self._quiet_until, self._wheel_until = now + GRACE_S, now + WHEEL_GRACE_S
        self._spread = None

    async def _sure(self) -> bool:
        """Is the browser still the machine's? Asked right before anything of the machine's goes out, and raises
        when it is not. While it is not known whose a move was this waits for the compositor, for `SURE_S` at
        most; without one it waits to see where a mouse that has only just begun to move is going. True when it
        had to wait: what was looked at before that is old by now. Else it has not let go of the loop at all, so
        nothing can have been heard since."""
        waited, until = False, self._now() + SURE_S
        while self.holder == "machine" and not self.ended:
            now, asking = self._now(), self._confirming
            if asking is None and (self._base is not None or now - self._moved_at >= FLICK_S):
                break
            if now >= until:
                if self._strayed():
                    self.take("took")
                break
            waited = True
            if asking is not None:
                await asyncio.wait({asking}, timeout=until - now)
            else:
                await asyncio.sleep(0.02)
        if self._unseen and self.holder == "machine" and not self.ended:
            self.take("hidden" if await self.hands.shown() is False else "took")    # nothing is done where nobody looks
        self.may()
        return waited

    async def _steady(self, holds) -> bool:
        """`holds()`, with nothing between it and what goes out next: asked again when it took a while to know whose
        a move of the mouse was."""
        while True:
            await self._sure()
            if not await self._past_alerts(holds):
                return False
            if not await self._sure():
                return True

    def _sent(self, what: str, key: str = "") -> None:
        """Something of the machine's has just gone out: from here on a stop comes too late for it."""
        if what == "move":
            return
        self._inputs += 1
        self._put = True
        verb, name = (self.doing or {}).get("verb"), (self.doing or {}).get("name", "")
        if what == "press" and verb == "click":
            self.went = {"kind": "click", "name": name}
        elif what == "words" or (key == "Backspace" and verb == "type"):    # (that is how a box is emptied)
            self.went = {"kind": "type", "name": name}
        elif what == "key" and (verb == "key" or key == "Enter"):
            self.went = {"kind": "key", "name": name if verb == "key" else key}

    async def _listens(self, spot: Spot) -> None:
        """Would the person be heard where the machine is about to press? A page that was open before the hands
        came can keep every event to itself. The machine's own mouse shows it: where that is not heard, nobody's
        is, and the hands stay off."""
        el, tab = spot.el, self.tab
        if (el.sid, el.frame) in self._hears:
            return
        for wait in (0.0, 0.0, 0.2):
            if wait:
                await asyncio.sleep(wait)
            got = await tab.run("heard", None, el.frame, el.sid)
            if not isinstance(got, dict) or got.get("mine") or not got.get("late"):
                self._hears.add((el.sid, el.frame))
                return
            await tab.hover(spot.x, spot.y)
        if not (await tab.run("heard", None, el.frame, el.sid) or {}).get("mine"):
            raise Refusal(REFUSED, DEAF)

    async def _out_of_sight(self) -> None:
        """The page is not on the screen any more, and it was not an act that did it."""
        await asyncio.sleep(0.4)
        tab = self.tab
        if self.holder != "machine" or self.ended or self._work is not None or tab is None or tab.gone:
            return
        if (await tab.page()).get("hidden") is True and self.holder == "machine" and self._work is None:
            self.take("hidden" if await self.hands.shown() is False else "took")

    # -- what the person did --

    def _note(self, entry: dict) -> None:
        self.did.append(entry)
        del self.did[:-MAX_DID]
        self._changed()

    def _note_click(self, name) -> None:
        name = one_line(self.hands.clean(str(name or "")), MAX_NAME)
        if name:
            self._note({"kind": "click", "name": name})

    def _note_page(self, url: str, tab_id: str) -> None:
        url = bare(self.hands.clean(url))
        if not url or url == self._page:
            return
        self._page = url
        entry = {"kind": "page", "url": url, "title": ""}
        self._note(entry)
        self.hands.spawn(self._title(entry, tab_id))

    async def _title(self, entry: dict, tab_id: str) -> None:
        """The page's title, when it has one: a page is noted before it is there."""
        for wait in (0.5, 2.0):
            await asyncio.sleep(wait)
            tab = self.tab
            if self.ended or tab is None or tab.gone or entry not in self.did:
                return
            with contextlib.suppress(cdp.CdpError, Asked):
                info = (await tab.ask("Target.getTargetInfo", {"targetId": tab_id})).get("targetInfo") or {}
                if bare(str(info.get("url") or "")) != entry["url"]:
                    return
                title = one_line(self.hands.clean(str(info.get("title") or "")), 200)
                if tab_id == tab.id:
                    tab.title = str(info.get("title") or "")
                if title and title != entry["title"] and title not in entry["url"]:
                    entry["title"] = title
                    self._changed()

    def _went(self, tab: HandTab, data: dict) -> None:
        if not data["within"]:
            self.typed, self._before = False, self.hands.written(tab.loader)
        if self.holder == "machine":
            self._leaves(data)
        if self.holder == "person":
            self._note_page(tab.url, tab.id)

    def _leaves(self, data: dict) -> None:
        """The page goes somewhere, or has gone. When neither it nor the machine asked for that it was the person,
        from the address bar or with Back or Reload, whatever the machine is in the middle of. Only a page that
        goes back by itself looks the same, and it does that after a press."""
        if data["asked"] or self.holder != "machine":
            return
        lately = (self._put and self._work is not None) or self._now() - self._acted < BACK_S
        if not (data["back"] and lately):
            self.take("took")
            self._page = ""             # (the same page, loaded again, is told of too)

    # -- the button that waits for the person --

    def _pressed(self) -> None:
        """They pressed it themselves."""
        if self._wanted is None:
            return
        if self.holder == "machine":
            self.take("pressed")
        else:
            self.why = "pressed"
        if self.tab is not None:            # what was written there has gone out
            self.hands.sent(self.tab.loader)
        self._unwant()

    def _vanished(self) -> None:
        """The button that waited is not on the page any more, and nobody was seen to press it. The person may have
        sent the thing with a key, or thrown it away: that it is gone is all that can be said. When the machine
        has done something since, it was that."""
        if self._wanted is None:
            return
        if self.holder == "person" or self._wanted["inputs"] == self._inputs:
            self.did.append({"did": "gone", "name": self.wants})
            del self.did[:-MAX_DID]
        if self.holder == "person":
            self.why = "gone"
        self._unwant()

    async def _still_waits(self) -> None:
        """A frame has gone. Was the button that waits in one that was inside it?"""
        wanted, tab = self._wanted, self.tab
        if wanted is None or tab is None or tab.gone:
            return
        with contextlib.suppress(cdp.CdpError, Asked):
            try:
                await tab.handle(wanted["el"])
            except Stale:
                if self._wanted is wanted:
                    self._vanished()

    async def _again(self) -> None:
        """The page has drawn the button that waits anew: it is the new one that waits now."""
        wanted, tab = self._wanted, self.tab
        if wanted is None or tab is None or tab.gone:
            return
        with contextlib.suppress(cdp.CdpError, Asked):
            el = await tab.waiting(wanted["el"])
            if el is not None and self._wanted is wanted:
                wanted["el"] = el
                if self._work is None:
                    await self._to_wanted()

    def _unwant(self, tell: bool = True) -> None:
        wanted, self._wanted, self.wants = self._wanted, None, None
        if tell:
            self._changed()
        tab = self.tab
        if wanted is not None and tab is not None and not tab.gone:
            el = wanted["el"]
            self.hands.spawn(self._quietly(tab.run("unwant", frame=el.frame, sid=el.sid)))
            self.hands.spawn(self._quietly(tab.run("letgo", {"pointer": False}) if self.holder == "person"
                                           else tab.run("rested", {"ms": 0})))

    async def _to_wanted(self, glide: bool = False) -> None:
        """The pointer is on the button that waits, wherever that is now. When it is out of sight nothing
        points at it, until the page is scrolled to it."""
        wanted, tab = self._wanted, self.tab
        if wanted is None or tab is None or tab.gone:
            return
        label = self._label("Yours", self.wants or "")
        with contextlib.suppress(cdp.CdpError, Asked):
            try:
                spot = await tab.locate(wanted["el"], scroll=False)
            except (Stale, Covered):
                await tab.run("back", {"label": label})
                return
            if glide:
                await self._glide(spot, label, dwell=0)
            if self._wanted is wanted:          # (they may have pressed it meanwhile)
                await self._wait_there(spot, label)

    async def _wait_there(self, spot: Spot, label: str) -> None:
        """The pointer goes along with what it is on when the page scrolls."""
        at = spot.drawn
        self._at = {"x": at["x"], "y": at["y"]}
        with contextlib.suppress(Stale):
            await self.tab.on(await self.tab.outermost(spot.el), "wait",
                              {**at, "label": label,
                               "whole": spot.el.frame == self.tab.main})

    # -- one act at a time --

    async def act(self, work):
        """Runs one act (`work()`), alone on the hand and stopped by whoever takes or ends it, and gives its
        answer."""
        self.touch()
        until = self._now() + ACT_S
        try:
            await asyncio.wait_for(self._lock.acquire(), ACT_S)
        except TimeoutError:
            raise Refusal(PAGE, NOT_ANSWERING) from None
        task = None
        try:
            self.may()
            if self._rest is not None:
                self._rest.cancel()
            self._alert, self._alerts = "", 0
            self.went, self._put = None, False
            task = self._work = asyncio.ensure_future(self._through_dialogs(work))
            try:
                await asyncio.wait({task}, timeout=max(0.1, until - self._now()))
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.wait({task}, timeout=3.0)
            try:
                return self._outcome(task)
            except Refusal as e:
                # (the others say that it could not be done, and it was not)
                e.went = self.went if e.code in (TAKEN, HIDDEN, NO_HAND, NO_TAB, PAGE, STALE) else None
                raise
        finally:
            self._work = None
            self._asked = self._now()
            if self._put:
                self._acted = self._asked
            if self.doing is not None:
                self.doing = None
                self._changed()
            self._lock.release()
            tab = self.tab
            if tab is not None and not tab.gone and not self.ended:
                with contextlib.suppress(cdp.CdpError):
                    await tab.forget()
                if self.holder == "machine" and task is not None:
                    self._rest = self.hands.spawn(self._at_rest())
                if self._unseen:
                    self.hands.spawn(self._out_of_sight())

    async def _at_rest(self) -> None:
        """After an act: the label goes, and the pointer goes back to a button that waits."""
        await self._quietly(self.tab.run("rested", {"ms": int(LABEL_S * 1000)}) if self._wanted is None
                            else asyncio.sleep(0.9))
        if self._wanted is not None and self._work is None and self.holder == "machine":
            await self._to_wanted(glide=True)

    def may(self) -> None:
        if self.ended:
            raise Refusal(NO_HAND, IS_GONE)
        if self.holder == "person":
            raise Refusal(TAKEN, IS_TAKEN)

    def _outcome(self, task: asyncio.Task):
        if not task.done() or task.cancelled():
            self.may()                      # taken or ended in the middle of it: that is the answer
            raise Refusal(PAGE, NOT_ANSWERING)
        error = task.exception()
        if error is None:
            return task.result()
        if isinstance(error, Refusal):
            raise error
        if isinstance(error, Stale):
            raise Refusal(STALE, IS_STALE)
        if isinstance(error, Covered):
            raise Refusal(COVERED, IS_COVERED)
        if isinstance(error, cdp.Gone):
            self._closed()
            raise Refusal(NO_TAB, GONE)
        if isinstance(error, (cdp.Timeout, Asked)):
            raise Refusal(PAGE, NOT_ANSWERING)
        if isinstance(error, cdp.Failed):
            raise Refusal(PAGE, UNREADABLE)
        raise error

    async def _through_dialogs(self, work):
        """An alert that was up before the act had done anything is put away and the act begun again. One that
        came later is put away too, and the act is not done twice."""
        for _ in range(3):
            tab = self.tab
            if tab is not None:
                tab.touched = False
            try:
                return await work()
            except Asked:
                touched = tab is not None and (tab.touched or self.tab is not tab)
                stopped = await self._dialog()
                if stopped is not None:
                    return stopped
                if touched:
                    return await self._after(before=self._yes)
        return await work()

    async def _dialog(self) -> dict | None:
        """The page's own dialog: an alert only says something, so it is read and put away once the person has
        had time to see it. Anything else is a question, and answering it is the person's (the browser shows
        it)."""
        dialog = self.tab.dialog
        if dialog is None:
            return None
        words = one_line(self.hands.clean(dialog["words"]), 500)
        if dialog["type"] == "alert" and self._alerts < 3:
            self._alerts += 1
            self._alert = words
            await asyncio.sleep(ALERT_S)
            if self.tab.dialog is dialog:
                await self.tab.answer_dialog()
            return None
        self._alert = words
        self.take("dialog")
        return await self._answer(False, stop={"why": "dialog", "button": ""})

    async def _answer(self, done: bool, happened=(), stop: dict | None = None, **more) -> dict:
        await self.tab.page()
        out = {"done": done, "page": self._where(), "own": self.tab.own,
               "happened": list(dict.fromkeys(happened)), "stop": stop, "untrusted": True, **more}
        if self._alert:
            out["alert"] = self._alert
        return out

    async def _ready(self) -> None:
        """Before an act on the page: it is there, it is in front of the person, and the mouse is where it
        is."""
        tab = self.tab
        if tab is None:
            raise Refusal(NO_TAB, NO_PAGE)
        if tab.gone:
            raise cdp.Gone("closed")
        if await self.hands.shown() is False:
            self.take("hidden")
            raise Refusal(HIDDEN, IS_HIDDEN)
        for _ in range(12):
            if (await tab.page()).get("hidden") is not True:
                self._unseen = False
                break
            if self._now() > self._quiet_until + 1.0:
                self.take("took")           # they went to another tab
                raise Refusal(TAKEN, IS_TAKEN)
            await asyncio.sleep(0.15)       # it is only just coming to the front
        await self._baseline()
        self.may()
        tab.held = True
        await tab.run("hold", {"up": True})

    # -- tabs --

    async def _enter(self, record: dict, own: bool, keep: bool = False) -> None:
        """The hands go on a tab, and off the one they were on. `keep`: they may come back to that one."""
        address = cdp.local_address(record)
        if address is None:
            raise Refusal(NO_TAB, "That page cannot be reached.")
        try:
            new = await HandTab.open(record["id"], address, own, self.mark, self.still, self.told)
        except (cdp.Timeout, Asked):    # it said something before the hands were there to hear it
            raise Refusal(PAGE, SPEAKS) from None
        except (cdp.CdpError, OSError, ValueError, ws.WebSocketError):
            raise Refusal(NO_TAB, "That page cannot be reached just now.") from None
        new.clear, new.sent = self._sure, self._sent
        old, self.tab = self.tab, new
        self.refs.drop(None)
        self._hears.clear()
        self.typed = self._unseen = False
        self._before = self.hands.written(new.loader)
        if self._wanted is not None:
            self._wanted, self.wants = None, None
            self._changed()
        if old is not None:
            self._back = [*self._back, (old.id, old.own)][-4:] if keep else []
            # A takeover in this moment stops the act and not the letting go.
            await asyncio.shield(self.hands.spawn(old.close()))
        self._panel_moved()
        new.held = True
        page = await new.page()
        if page.get("ready") not in (None, "complete"):
            new.nav = "arrived"
        elif (str(page.get("url") or "") in ("", "about:blank")
              and record.get("url") not in ("", "about:blank")):
            new.nav = "going"               # still on its way to its first page
        await self._quietly(new.run("hold", {"up": True}))

    async def _borrow(self) -> None:
        """The tab in front of the person: "this page"."""
        tabs = [t for t in await self.hands.tabs()
                if urlsplit(str(t.get("url") or "")).scheme in ("http", "https", "file")]
        if not tabs:
            raise Refusal(NO_TAB, NO_PAGE)
        left = []
        for tab in tabs[:6]:                # the browser lists the one used last first
            place = await self.hands.place(tab)
            if place == "front":
                left = [(tab, place)]
                break
            if place != "apart":
                left.append((tab, place))
        # A page too busy to answer is asked once more and with patience: it may be a call that is still loading.
        while left and left[0][1] == "unknown":
            place = await self.hands.place(left[0][0], SLOW_S)
            if place == "unknown" and calls.in_a_call(left[0][0].get("url")):
                raise Refusal(PAGE, SPEAKS)     # a call, or a page of its service in the panel: neither is guessed at
            if place != "apart":
                break
            left.pop(0)
        if not left:
            raise Refusal(NO_TAB, NO_PAGE)
        front = left[0][0]
        if front["id"] == self.hands.avoid():
            raise Refusal(REFUSED, CONNECTS)
        self.from_setup = False
        await self.hands.bring(front["id"])
        await self._enter(front, own=False)

    async def _follow(self, tab_id: str) -> bool:
        """The press opened a new tab, which is in front of the person now: the hands go on there."""
        until = self._now() + OPENING_S
        while self._now() < until:
            record = next((t for t in await self.hands.tabs() if t["id"] == tab_id), None)
            if record is not None and (record.get("url") or self._now() > until - 1.5):
                await self._enter(record, own=True, keep=True)
                return True
            await asyncio.sleep(0.1)
        return False                        # it closed itself again (a download)

    async def _return(self) -> bool:
        """The window a press opened closed itself: the hands go back to the page it was opened from."""
        while self._back:
            tab_id, own = self._back.pop()
            record = next((t for t in await self.hands.tabs() if t["id"] == tab_id), None)
            if record is not None:
                left = self._back
                await self._enter(record, own=own)
                self._back = left
                return True
        return False

    # -- the pointer --

    async def _glide(self, spot: Spot, label: str, dwell: float | None = None) -> None:
        """The pointer goes to the spot with its label, and is there a moment. This is the time the person
        has."""
        tab = self.tab
        ms = 0 if self.still else int(GLIDE_S * 1000)
        start = self._at
        if start is None:                   # it comes in from below, where the pill is
            size = await tab.page()
            start = {"x": float(size.get("w") or 800) / 2, "y": float(size.get("h") or 600) - 12}
        at = spot.drawn
        self._at = {"x": at["x"], "y": at["y"]}
        await tab.run("glide", {**at, "label": label, "ms": ms, "from": start}, wait=True,
                      timeout=ms / 1000 + 3.0)
        dwell = (STILL_DWELL_S if self.still else DWELL_S) if dwell is None else dwell
        if dwell:
            await asyncio.sleep(dwell)
            await self._listens(spot)

    async def _aim(self, el: El) -> tuple[Spot, str]:
        """Where the element is and what it is, and its name as a person would say it."""
        spot = await self.tab.locate(el)
        await self.tab.look_round(spot)
        return spot, self._name(spot.about.get("name") or el.name)

    async def _still_there(self, el: El, spot: Spot) -> Spot:
        """The spot as it is now, the pointer moved along if the page has moved meanwhile."""
        for _ in range(4):
            now = await self.tab.locate(el)
            if abs(now.x - spot.x) <= 2 and abs(now.y - spot.y) <= 2:
                break
            at = now.drawn
            await self.tab.run("nudge", at)
            self._at = {"x": at["x"], "y": at["y"]}
            spot = now
            await asyncio.sleep(0.12)
        else:
            now = await self.tab.locate(el)
        await self.tab.look_round(now)
        return now

    def _name(self, name: str) -> str:
        return one_line(self.hands.clean(name), MAX_NAME)

    @staticmethod
    def _label(verb: str, name: str) -> str:
        name = name if len(name) <= MAX_LABEL else name[:MAX_LABEL - 1].rstrip() + "…"
        return f"{verb}: {name}" if name else verb

    # -- the guard --

    def _judge(self, how: str, about: dict):
        """leaving.py's word on a press, a key or typing. A guard that breaks holds everything back."""
        try:
            top = urlsplit(self.tab.url)
            told = {k: about[k] for k in _TARGET if about.get(k) is not None}
            told |= {k: leaving.Box(**about[k]) for k in ("only_box", "list_box") if about.get(k)}
            if told.get("editable") and told.get("role") in ("", "generic", None):
                told["role"] = "textbox"
            # The page says what is written on it: these hands are not the first here, and the person writes too. What
            # they wrote themselves is kept as well, for a page that takes the words out of the box. What the hands of
            # an earlier turn wrote counts until that box is seen to be empty: a preview hides it, the next step of a
            # form takes it away, and in a frame of another site nobody sees it.
            typed = (self.typed or any(self._is_said(leaving.Box(**b)) for b in about.get("written") or ())
                     or not set(self._before).issubset(about.get("blank") or ()))
            own_way = self.from_setup and bool(self.setup)
            consent = own_way or (bool(self.setup) and leaving.loopback_redirect(self.tab.url))
            target = leaving.Target(**told, top_host=(top.hostname or "").lower(), path=top.path, typed=typed,
                                    setup=self.setup, own_way=own_way, consent=consent)
            stop = getattr(self.guard, how)(target)
            if stop is None and how == "enter" and about.get("item"):
                return self._judge("click", about["item"])
            return stop
        except Exception as e:  # noqa: BLE001 - whatever is wrong with it, the button is the person's
            self.hands.log(f"the guard: {type(e).__name__}")
            return leaving.Stop("unreadable", self._name(str(about.get("name") or "")))

    def _pressing_on(self) -> None:
        """A press is about to be made on this page. The way that `connect_start` opened stays the machine's own while
        its presses are on the settings and consent pages of what is being set up, and any other press ends it. No
        press starts it, so a link to such a page from anywhere else does not (docs/design/setting-up.md, rule 4)."""
        here = getattr(self.guard, "setting_up_page", None)
        if here is None or not self.setup or self.tab is None:
            self.from_setup = False
            return
        url = self.tab.url
        self.from_setup = self.from_setup and (here(url, self.setup) or here(url, self.setup, consent=True))

    def _comes_filled(self, kind: str) -> bool:
        """A box of many lines on a page of what is being set up, on the way that `connect_start` opened: what it holds,
        an app's manifest, came with the address, and words typed over it would make somebody else's app that the
        presses after it are still eased for (docs/design/setting-up.md, rule 4)."""
        here = getattr(self.guard, "setting_up_page", None)
        if not (self.from_setup and self.setup and here and self.tab is not None and kind in ("area", "rich")):
            return False
        url = self.tab.url
        return here(url, self.setup) or here(url, self.setup, consent=True)

    def _is_said(self, box: leaving.Box) -> bool:
        """Whether what is in a box may be words to somebody, and not what is looked for."""
        wrote = getattr(self.guard, "wrote", None)
        return wrote is None or wrote(box)

    def _is_written(self, kind: str, about: dict, text: str) -> bool:
        """Whether typing this into a box of the page has put words to somebody there."""
        if not text or kind not in ("text", "area", "rich"):
            return False
        try:
            return self._is_said(leaving.Box(
                about.get("input_type") or "", about.get("role") or "", about.get("name") or "",
                about.get("ident") or "", any(r == "search" for r, _ in about.get("above") or ()), kind != "text",
                leaving.much(text)))
        except Exception as e:  # noqa: BLE001 - as above
            self.hands.log(f"the guard: {type(e).__name__}")
            return True

    def _answers(self, url: str) -> bool:
        opening = getattr(self.guard, "opening", None)
        try:
            return opening is not None and opening(url) is not None
        except Exception as e:  # noqa: BLE001 - as above
            self.hands.log(f"the guard: {type(e).__name__}")
            return True

    async def _stopped(self, stop, spot: Spot | None, name: str = "", key: bool = False) -> dict:
        """The act is not done. A button that reaches people keeps the pointer; everything else is the
        person's now."""
        answer = {"why": stop.why, "button": self._name(stop.button) if stop.why == "leaving" else ""}
        if stop.why not in STAYS:
            self.take(stop.why)
            return await self._answer(False, stop=answer)
        name = answer["button"] or (name if stop.why == "leaving" else "") or THIS_BUTTON
        if stop.why == "leaving":
            answer["button"] = name
        if spot is not None:
            label = self._label("Yours", name)
            await self._glide(spot, label)
            await self.tab.on(spot.control or spot.object, "want", {"name": name, "enter": key}, spot.el.sid)
            await self._wait_there(spot, label)
            self._wanted = {"el": spot.el, "enter": key, "inputs": self._inputs}
        self.wants = name
        self._changed()
        return await self._answer(False, stop=answer)

    async def _enter_stopped(self, stop, handle: str, el: El) -> dict:
        """Enter would send: the pointer goes to the button that does the same, or to the line of a menu that Enter
        would choose, or stays on the box."""
        tab, spot, key = self.tab, None, False
        if stop.why in STAYS:
            button = None
            for name, arg in () if stop.button == leaving.ENTER else (("submit", None), ("beside", stop.button)):
                button = button or await tab.on(handle, name, arg, el.sid, value=False)
            item = await tab.on(handle, "item", None, el.sid, value=False)
            if item and self._judge("click", await tab.about(item, el.sid, el.frame)) is not None:
                button = item
            for at in ([await tab.element(button, el.sid, el.frame)] if button else []) + [el]:
                with contextlib.suppress(Stale, Covered):
                    spot, _ = await self._aim(at)
                    key = at is el
                    break
        return await self._stopped(stop, spot, key=key)

    # -- after a press --

    async def _after(self, frames=(), before=None, **more) -> dict:
        """What the act did, once the page has settled."""
        tab, happened = self.tab, []
        try:
            how, changed = await tab.settled(frames)
            while how == "asked":
                stopped = await self._dialog()
                if stopped is not None:
                    return stopped
                happened.append("alert")
                how, changed = await tab.settled(frames)
        except cdp.Gone:
            if not await self._return():
                raise
            await self.tab.settled(most=4.0)
            return await self._answer(True, ["navigated"], **more)
        if how == "file":
            self.take("file")
            return await self._answer(False, happened, stop={"why": "file", "button": ""})
        if tab.moved:
            happened.append("navigated")
        if tab.downloads:
            happened.append("download")
        if how == "tab":
            try:
                followed = await self._follow(tab.opened[-1])
            except Refusal:             # it says something to the person, and only they can answer
                self.take("dialog")
                return await self._answer(False, happened, stop={"why": "dialog", "button": ""})
            if followed:
                happened.append("new_tab")
                how, _ = await self.tab.settled()
        if self.tab.failed:
            raise Refusal(PAGE, NOT_OPENED)
        if how == "busy":
            happened.append("still_loading")
        if not happened and not changed and not tab.requests and not (before is not None and await before()):
            happened.append("not_changed")
        await self._quietly(self.tab.run("hold"))        # a dialog the press opened may lie over it now
        return await self._answer(True, happened, **more)

    # -- the acts --

    def _el(self, ref: str) -> El:
        el = self.refs.get(ref)
        if el is None:
            raise Refusal(STALE, IS_STALE)
        return el

    async def open(self, url: str, trusted: bool = False) -> dict:
        """`trusted`: the address is the machine's own, for a connection that is being set up (agentd's word, never
        the model's), so a page it leads to may let the app in."""
        if self._answers(url):      # a mail's "Yes, I am coming" is a link: opening it is the answer
            raise Refusal(REFUSED, "Opening that address answers somebody, so it is the user's to open.")
        self.from_setup = trusted
        self._do("open", host=one_line(host_of(url), 200))
        tab = self.tab
        ours = tab is not None and tab.own and not tab.gone
        if ours:
            try:
                await self._ready()
            except cdp.Timeout:
                ours = False        # a page that hangs goes nowhere: another tab does
        if ours:
            tab.begin()
            got = await tab.navigate(url)
            if got.get("isDownload"):
                tab.nav, tab.downloads = None, 1
            elif got.get("errorText"):
                await tab.settled(most=2.0)
                raise Refusal(PAGE, NOT_OPENED)
        else:
            abandon = threading.Event()     # set when nobody wants the page any more
            try:
                record = await self.hands.open_tab(url, abandon)
            except asyncio.CancelledError:
                abandon.set()
                raise
            await self._enter({**record, "url": url}, own=True)
            await self._baseline()
        return await self._after(before=self._yes)

    @staticmethod
    async def _yes() -> bool:
        return True

    async def look(self, find: str | None) -> dict:
        if self.tab is None:
            await self._borrow()
        await self._ready()
        self._do("look")
        tab = self.tab
        how = "settled"
        if tab.loading:
            how, _ = await tab.settled(most=4.0)
        at = look.Look(tab, self.refs, self._is_secret)
        lines = await at.take()
        height = float((await tab.page()).get("h") or 800)
        if find:
            text = (look.write(look.find(lines, find), height, look.FIND_MAX)
                    or "(Nothing on the page has those words.)")
        else:
            text = look.write(lines, height) or "(There is nothing on the page.)"
        self.refs.shown(lines)
        return await self._answer(True, ["still_loading"] if how == "busy" else [],
                                  text=self.hands.clean(text),
                                  links=[self.hands.clean(u) for u in await at.links()])

    def _is_secret(self, about: dict) -> bool:
        """Is what this box holds for nobody to read: a password, a code, a card? The guard says so as it does
        when the hands are to type in it. One that breaks says yes."""
        stop = self._judge("typing", about)
        return stop is not None and stop.why in ("signin", "code", "pay", "unreadable")

    async def click(self, ref: str) -> dict:
        el = self._el(ref)
        await self._ready()
        tab = self.tab
        spot, name = await self._aim(el)
        if spot.other:
            raise Refusal(STALE, IS_OTHER)
        if spot.about.get("tag") in ("select", "option"):
            raise Refusal(BAD_REQUEST,
                          "That is a list of choices. Type the words of the choice into it instead.")
        stop = self._judge("click", spot.about)
        if stop is None:
            self._do("click", name)
            await self._glide(spot, self._label("Click", name))
            await tab.hover(spot.x, spot.y)
            await tab.run("tap")
            spot = await self._still_there(el, spot)
            stop = self._judge("click", spot.about)
        if stop is not None:
            return await self._stopped(stop, spot, name)
        if spot.other:
            raise Refusal(STALE, IS_OTHER)
        self._pressing_on()
        return await self._press(spot)

    async def _right_there(self, el: El) -> tuple[Spot, leaving.Stop | None]:
        """Where the element is, and the guard's word on it, looked up once more with nothing between that and the
        press: the page had time to change. And again when the mouse moved meanwhile and it took a while to know
        whose move it was."""
        for _ in range(5):
            await self._sure()
            now = await self.tab.locate(el, scroll=False)
            await self.tab.look_round(now)
            stop = self._judge("click", now.about)
            if stop is not None:
                return now, stop
            if now.other:
                raise Refusal(STALE, IS_OTHER)
            await self.tab.aim(now)
            if not await self._sure():
                return now, None
        raise Refusal(PAGE, FIDGETS)

    async def _pressed_on(self, el: El) -> tuple[Spot, leaving.Stop | None]:
        """Presses the element, or says what stops that. A page that moves everything at that very moment is
        given a few tries: a press that came down beside it was none."""
        for _ in range(4):
            now, stop = await self._right_there(el)
            if stop is not None or await self.tab.press(now):
                return now, stop
            self.went = None
        raise Refusal(PAGE, RESTLESS)

    async def _press(self, spot: Spot) -> dict:
        tab, sid = self.tab, spot.el.sid
        frames = list(dict.fromkeys([(None, tab.main), (sid, spot.el.frame)]))
        was = await tab.on(spot.control, "state", None, sid)

        async def differs() -> bool:
            if spot.about.get("editable"):
                return True         # it has the keyboard now, which is what the press was for
            with contextlib.suppress(cdp.Failed):
                return await tab.on(spot.control, "state", None, sid) != was
            return True
        tab.begin()
        await tab.choosers(True)
        try:
            await tab.watch(frames)
            now, stop = await self._pressed_on(spot.el)
            if stop is not None:
                return await self._stopped(stop, now, self._name(now.about.get("name") or ""))
            return await self._after(frames, differs)
        finally:
            if not tab.gone:
                await tab.choosers(False)

    async def type(self, ref: str, text: str, add: bool, enter: bool) -> dict:
        el = self._el(ref)
        await self._ready()
        tab = self.tab
        if await tab.is_other(el):
            raise Refusal(STALE, IS_OTHER)
        handle = await tab.on(await tab.handle(el), "field", None, el.sid, value=False)
        if handle is None:
            raise Refusal(NOT_FIELD, IS_NOT_FIELD)
        if (await tab.element(handle, el.sid, el.frame)).backend != el.backend:
            el = await tab.element(handle, el.sid, el.frame)
        kind = await tab.on(handle, "kind", None, el.sid)
        about = await tab.about(handle, el.sid, el.frame)
        stop = self._judge("typing", about)
        if stop is not None:
            return await self._stopped(stop, None)
        if not kind["kind"]:
            raise Refusal(NOT_FIELD, IS_NOT_FIELD)
        if kind["shut"]:
            raise Refusal(NOT_FIELD, IS_SHUT)
        if self._comes_filled(kind["kind"]):
            raise Refusal(REFUSED, SETUP_FILLED)
        tab.begin()
        frames = list(dict.fromkeys([(None, tab.main), (el.sid, el.frame)]))
        if kind["kind"] in ("select", "set"):
            changed = await self._set(el, handle, kind, text)
        else:
            to_somebody = str(about.get("box") or "") if self._is_written(kind["kind"], about, text) else None
            handle, el, changed = await self._write(el, handle, kind, text, add, to_somebody)
        if isinstance(changed, dict):
            return changed              # the choice is the person's, or the page asks something about it

        async def differs() -> bool:
            return changed
        if not enter:
            return await self._after(frames, differs)
        how, _ = await tab.settled(frames, most=2.0)
        if how == "asked":
            stopped = await self._dialog()
            if stopped is not None:
                return stopped
        if kind["kind"] in ("select", "set"):       # chosen without the keyboard, which is on something else still
            handle, el = await self._keyboard_on(handle, el, swaps=False)
        return await self._enter_key(KEYS["Enter"], handle, el)

    async def _choosing(self, el: El, handle: str, name: str):
        """The guard's word on a choice in a list: some lists do what is chosen at once."""
        about = await self.tab.about(handle, el.sid, el.frame)
        return self._judge("click", {**about, "role": "option", "tag": "option", "name": name, "editable": False,
                                     "input_type": ""})

    async def _set(self, el: El, handle: str, kind: dict, text: str) -> bool | dict:
        """A list of choices, a date, a colour or a slider: set, since typing does nothing to one. A choice that is the
        person's gives the answer to that."""
        tab, words = self.tab, " ".join(text.split())
        if kind["kind"] == "select":
            choice = await tab.on(handle, "choose", {"text": words, "look": True}, el.sid)
            if not choice["found"]:
                raise Refusal(NOT_FOUND,
                              "More than one choice in that list has those words." if choice.get("several")
                              else "There is no such choice in that list.")
            verb, said = "Choose", self._name(choice["name"])
        else:
            verb, said = "Set", ""
        spot, name = await self._aim(el)
        self._do("type", name)
        await self._glide(spot, self._label(verb, said or name))
        if await tab.is_other(el):
            raise Refusal(STALE, IS_OTHER)
        await tab.watch([(el.sid, el.frame)])
        stop = None

        async def may_choose() -> bool:
            nonlocal stop
            again = await tab.on(handle, "choose", {"text": words, "look": True}, el.sid)
            stop = await self._choosing(el, handle, again.get("name") or said)
            return stop is None
        if kind["kind"] == "select" and not await self._steady(may_choose):
            return await self._stopped(stop, spot, said)
        if kind["kind"] == "select":
            self._pressing_on()                 # (some lists do what is chosen at once, as a button would)
        await self._sure()
        if tab.dialog is not None:          # up before the choice, which is made once the alert is gone
            raise Asked
        self._sent("words")                 # (no input, but the page is told of it all the same)
        try:
            does = "choose" if kind["kind"] == "select" else "set"
            got = await tab.on(handle, does, {"text": words}, el.sid)
        except Asked:           # it is chosen, and must not be again: the page had something to say about it
            stopped = await self._dialog()
            return stopped if stopped is not None else True
        if kind["kind"] == "select":
            if not got["found"]:
                raise Refusal(NOT_FOUND, "There is no such choice in that list.")
            return not got["same"]
        if not got:
            like = {"date": "2026-12-31", "time": "14:30", "month": "2026-12", "week": "2026-W52",
                    "datetime-local": "2026-12-31T14:30", "color": "#d97757"}.get(kind["type"], "50")
            raise Refusal(BAD_REQUEST, f"That box takes a value like {like}.")
        return True

    async def _write(self, el: El, handle: str, kind: dict, text: str, add: bool,
                     to_somebody: str | None = None) -> tuple[str, El, bool]:
        """Words into a box, a few at a time so that they are seen to be written. Gives the box they went
        into. `to_somebody`: what the box is called, when they may be words to somebody."""
        tab = self.tab
        if kind["kind"] == "text":
            text = re.sub(r"\s*\n\s*", " ", text)       # in a box of one line it is nothing, or Enter
        spot, name = await self._aim(el)
        self._do("type", name)
        await self._glide(spot, self._label("Type", name))
        spot = await self._still_there(el, spot)
        stop = (self._judge("click", spot.about)
                or self._judge("typing", await tab.about(handle, el.sid, el.frame)))
        if stop is not None:
            raise Refusal(PAGE, MOVED_ON)
        if spot.other:
            raise Refusal(STALE, IS_OTHER)
        await tab.watch([(el.sid, el.frame)])
        if not await tab.focused(handle, el):
            if (await self._pressed_on(el))[1] is not None:
                raise Refusal(PAGE, MOVED_ON)
            await asyncio.sleep(0.05)
        handle, el = await self._keyboard_on(handle, el)

        async def on_it() -> bool:
            return await tab.focused(handle, el)
        await tab.on(handle, "note", None, el.sid)
        if not await tab.on(handle, "caret", {"end": add}, el.sid) and add:
            await tab.key(*KEYS["End"])
        if not text and not add and not await tab.on(handle, "empty", None, el.sid):
            if not await self._steady(on_it):
                raise Refusal(PAGE, MOVED_ON)
            await tab.key(*KEYS["Backspace"])
        for piece in self._pieces(text):
            began = self._now()
            if not await self._steady(on_it):
                raise Refusal(PAGE, MOVED_ON)
            if to_somebody is not None:     # (now, not at the end: it can be cut short, and half counts too)
                self.typed = True
                self.hands.wrote(tab.loader, to_somebody)
                to_somebody = None
            try:
                await tab.insert(piece)
            except Asked:           # the words are in; the page had something to say about them
                if await self._dialog() is not None:
                    raise Refusal(TAKEN, IS_TAKEN) from None
            if not self.still:
                await asyncio.sleep(max(0.0, CHUNK_S - (self._now() - began)))      # (the looking is part of it)
        return handle, el, bool(await self._past_alerts(lambda: tab.on(handle, "changed", None, el.sid)))

    async def _past_alerts(self, ask):
        while True:
            try:
                return await ask()
            except Asked:
                if await self._dialog() is not None:
                    raise Refusal(TAKEN, IS_TAKEN) from None

    def _pieces(self, text: str) -> list[str]:
        if self.still or len(text) <= 1:
            return [text] if text else []
        size = max(2, -(-len(text) // CHUNKS_MAX))
        return [text[i:i + size] for i in range(0, len(text), size)]

    async def _keyboard_on(self, handle: str, el: El, swaps: bool = True) -> tuple[str, El]:
        """The box has the keyboard. A page may answer a press on a box by opening another in its place (a
        search that unfolds): then that one is written in, once the guard has seen it. Not when the keyboard
        is only for a key (`swaps` False): a list that a choice draws anew leaves it on some other box."""
        tab = self.tab
        for attempt in range(3):
            if await tab.focused(handle, el):
                return handle, el
            other = await tab.active() if swaps else None
            if other is not None and attempt:
                at, sid, frame = other
                if (await tab.on(at, "kind", None, sid))["kind"] in ("text", "area", "rich"):
                    if self._judge("typing", await tab.about(at, sid, frame)) is not None:
                        raise Refusal(PAGE, MOVED_ON)
                    if self._comes_filled((await tab.on(at, "kind", None, sid))["kind"]):
                        raise Refusal(REFUSED, SETUP_FILLED)
                    return at, await tab.element(at, sid, frame)
            await tab.on(handle, "focus", None, el.sid)
            await asyncio.sleep(0.08)
        raise Refusal(NOT_FIELD, IS_NOT_FIELD) if swaps else Refusal(PAGE, KEYS_MOVED)

    async def key(self, key: str) -> dict:
        await self._ready()
        tab = self.tab
        on = await tab.active()
        handle, el = None, None
        if on is not None:
            handle = on[0]
            el = await tab.element(*on)
        self._do("key", key)
        if handle is None and key in ("Enter", "Space", "Backspace", "Delete"):
            # Nothing has the focus, but a page that draws itself (a sheet) takes the keys all the same.
            stop = self._judge("enter", {"host": one_line(host_of(tab.url), 200), "tag": "body"})
            if stop is not None:
                return await self._stopped(stop, None)
            if key in ("Backspace", "Delete"):
                raise Refusal(BAD_REQUEST, NOT_ERASED)
            if key == "Enter" and await tab.run("asks"):    # (a page can listen for it anywhere, and press OK for it)
                raise Refusal(BAD_REQUEST, NOBODYS)
        elif key in ("Enter", "Space", "Backspace", "Delete"):
            about = await tab.about(handle, el.sid, el.frame)
            if about.get("editable"):       # it changes what is written there, as typing does
                stop = self._judge("typing", about)
                if stop is not None:
                    return await self._stopped(stop, None)
            elif key in ("Backspace", "Delete"):        # a calendar would take the event away, a mailbox the mail
                raise Refusal(BAD_REQUEST, NOT_ERASED)
            if key == "Enter" or (key == "Space" and not about.get("editable")):
                return await self._enter_key(KEYS[key], handle, el)
        elif key in CHOOSE:
            about = await tab.about(handle, el.sid, el.frame)
            if about.get("tag") == "select" or about.get("role") == "radio":    # (it would be nobody's to judge)
                raise Refusal(BAD_REQUEST, CHOOSES)
        return await self._key(KEYS[key], handle, el, key)

    async def _under_key(self, key: tuple, handle: str, el: El) -> dict:
        """What the guard is told of the thing Enter or Space is pressed on. Space ticks a box and sends no form."""
        about = await self.tab.about(handle, el.sid, el.frame)
        return about if key[0] == "Enter" else {**about, "form_button": ""}

    async def _enter_key(self, key: tuple, handle: str, el: El) -> dict:
        """Enter, or Space on a button: the guard says whether it sends something."""
        stop = self._judge("enter", await self._under_key(key, handle, el))
        if stop is not None:
            return await self._enter_stopped(stop, handle, el)
        return await self._key(key, handle, el, "Enter" if key[0] == "Enter" else "Space", judged=True)

    async def _key(self, key: tuple, handle: str | None, el: El | None, name: str,
                   judged: bool = False) -> dict:
        tab = self.tab
        frames = [(None, tab.main)] + ([(el.sid, el.frame)] if el is not None else [])
        frames = list(dict.fromkeys(frames))
        if el is not None:
            with contextlib.suppress(Stale, Covered):
                await self._glide(await tab.locate(el), self._label("Press", name))
        before = await tab.on(handle, "state", None, el.sid) if handle is not None else None

        async def differs() -> bool:
            with contextlib.suppress(cdp.Failed, Stale):        # (the frame it was in has gone, for one)
                on = await tab.active()
                if on is None and handle is None:
                    return False
                return (on is None or handle is None or (await tab.element(*on)).place != el.place
                        or await tab.on(handle, "state", None, el.sid) != before)
            return True

        async def as_it_was() -> bool:
            """Does the key still go where it was judged for? A page may move the keyboard at any time, and a
            dialog that opens has it on its first button."""
            if judged and self._judge("enter", await self._under_key(key, handle, el)) is not None:
                return False
            if key[0] not in ("Enter", " ", "Backspace", "Delete"):
                return True
            return await tab.active() is None if el is None else await tab.focused(handle, el)
        tab.begin()
        await tab.watch(frames)
        await tab.choosers(True)
        try:
            if not await self._steady(as_it_was):
                raise Refusal(PAGE, KEYS_MOVED)
            if key[0] in ("Enter", " "):
                self._pressing_on()
            await tab.key(*key)
            return await self._after(frames, differs)
        finally:
            if not tab.gone:
                await tab.choosers(False)

    async def scroll(self, to: str, ref: str | None) -> dict:
        el = self._el(ref) if ref is not None else None
        await self._ready()
        self._do("scroll")
        tab = self.tab
        tab.begin()
        args = {"to": to, "still": self.still}
        handle = await tab.handle(el) if el is not None else None

        async def scroller(a: dict) -> dict:
            if handle is not None:
                return await tab.on(handle, "scroller", a, el.sid)
            return await tab.run("scroller", a)

        async def rest(y: float) -> dict:
            """Where it is once it has stopped, about a second at most."""
            for _ in range(24):
                await asyncio.sleep(0.05)
                at = await scroller({})
                if at.get("none") or at["y"] == y:
                    return at
                y = at["y"]
            return at
        was = await scroller({})
        if was.get("none"):
            return await self._answer(True, ["not_changed"])
        now = was
        if to in ("up", "down") and el is None:         # with the wheel: some pages listen for it
            await tab.wheel(was["px"], was["py"], (1 if to == "down" else -1) * round(was["h"] * 0.85))
            now = await rest(was["y"] - 1)
        if now["y"] == was["y"]:
            await scroller(args)
            now = await rest(was["y"] - 1)
        moved = now.get("y") != was["y"]
        await tab.settled(most=2.5)
        await self._quietly(tab.run("hold"))
        return await self._answer(True, [] if moved else ["not_changed"])

    async def read(self, start: int) -> dict:
        await self._ready()
        self._do("read")
        tab = self.tab
        if tab.loading:
            await tab.settled(most=4.0)
        parts = []
        for sid, frame in await tab.frames():
            try:
                parts.append(str(await tab.run("words", {"max": MAX_PAGE}, frame, sid) or ""))
            except (cdp.Failed, cdp.Timeout):
                continue            # a frame that is just going
        text = plain_text(self.hands.clean("\n\n".join(p for p in parts if p.strip())), MAX_PAGE)
        return await self._answer(True, text=text[start:start + MAX_READ],
                                  left=max(0, len(text) - start - MAX_READ))


class Hands:
    """The `hands_*` ops. `open_tab(url, abandon)`, `tabs()` and `avoid()` are the service's: how a page is
    opened, the tabs there are, and the one tab the hands must not touch. `panel` is browser.Panel, `cursor()`
    where the mouse is, `guard` a leaving.Table (when it is not given, the file's, read again when that changed)."""

    def __init__(self, open_tab, tabs, avoid=lambda: None, panel=None, cursor=None, guard=None,
                 clean=lambda text: text, log=lambda text: None):
        self.open_tab, self.tabs, self.avoid = open_tab, tabs, avoid
        self.panel = panel or browser.Panel()
        self.cursor = cursor or self._cursor
        self.guard, self.clean, self.log = guard, clean, log
        self.hand: Hand | None = None
        self._tasks: set[asyncio.Task] = set()
        self._beginning = asyncio.Lock()
        self._warming: asyncio.Task | None = None
        self._broken = ""
        self._written: dict[str, tuple[float, tuple[str, ...]]] = {}    # page -> when, and what its boxes are called

    def _cursor(self) -> tuple[int, int] | None:
        return cursor(self.panel.hypr)

    def spawn(self, coro) -> asyncio.Task:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._done)
        return task

    def _done(self, task: asyncio.Task) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None \
                and not isinstance(task.exception(), (cdp.CdpError, Asked, Stale, Covered, Refusal)):
            self.log(f"hands: {type(task.exception()).__name__}")

    # -- where words to somebody were written, from one hand to the next --

    def wrote(self, page: str, box: str) -> None:
        """A hand wrote words in this box of this page (HandTab.loader). Only what the box is called is kept."""
        if page:
            boxes = dict.fromkeys((*self.written(page), box))
            self._written.pop(page, None)
            self._written[page] = (time.monotonic(), tuple(boxes)[-MAX_BOXES:])
            for old in list(self._written)[:-MAX_PAGES]:
                del self._written[old]

    def written(self, page: str) -> tuple[str, ...]:
        """The boxes of this page a hand wrote in lately."""
        when, boxes = self._written.get(page, (0.0, ()))
        return boxes if time.monotonic() - when < WROTE_S else ()

    def sent(self, page: str) -> None:
        self._written.pop(page, None)

    def warm(self) -> None:
        """Reads the guard's table before anybody needs it: on a slow computer that takes seconds, and the first
        hand has five."""
        if self.guard is None:
            self._warming = self.spawn(asyncio.to_thread(leaving.load))

    async def close(self) -> None:
        """The service stops: nothing of ours is left on a page."""
        if self.hand is not None:
            with contextlib.suppress(Exception):
                await self.hand.end()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    # -- what is round the page --

    async def where(self) -> tuple[int, int] | None:
        """The compositor's cursor. None is "not known", which is never a reason to say that the mouse
        moved."""
        with contextlib.suppress(TimeoutError, OSError, RuntimeError, ValueError):
            return await asyncio.wait_for(asyncio.to_thread(self.cursor), 1.5)
        return None

    async def shown(self) -> bool | None:
        """Is the panel on the screen? None when nobody can say."""
        with contextlib.suppress(TimeoutError, OSError, RuntimeError, ValueError):
            return await asyncio.wait_for(asyncio.to_thread(self.panel.shown), 3.0)
        return None

    async def place(self, tab: dict, patience: float = 1.5) -> str:
        """Where this tab is: "front" (the one the panel shows), "behind" another, "apart": in a window of its own
        beside the panel, as a video call is (calls.py), or "unknown" when the page does not answer. A page apart is
        never "this page": everybody in the call would hear and see what the hands do there. Asked over a connection
        of its own, which leaves nothing behind."""
        address = cdp.local_address(tab)
        if address is None:
            return "unknown"
        try:
            session = await cdp.Session.open(tab["id"], address, lambda *a: None, timeout=patience)
        except (cdp.CdpError, OSError, ValueError, ws.WebSocketError):
            return "unknown"
        try:
            got = await session.evaluate(handpage.expression("page"), patience)
        except cdp.CdpError:
            return "unknown"
        finally:
            await session.close()
        if not isinstance(got, dict):
            return "unknown"
        # A page that fills the screen no longer says which kind of window it is in: a film in the panel, or a call.
        if got.get("apart") is True or (got.get("full") is True and not await self.filled()):
            return "apart"
        return "front" if got.get("hidden") is False else "behind"

    async def filled(self) -> bool:
        """Is it the panel's own window that fills the screen, and no call's? False when nobody can say. (Hyprland's 1
        is a window made as large as the desk, which its page knows nothing of.)"""
        def look() -> bool:
            hyprland = self.panel.hypr
            full = [str(c.get("class")) for c in hyprland.clients()
                    if isinstance(c, dict) and c.get("fullscreen") in (2, 3)] if hyprland.available else []
            return browser.CLASS in full and not any(name.startswith("chrome-") for name in full)
        with contextlib.suppress(TimeoutError, OSError, RuntimeError, ValueError, TypeError):
            return await asyncio.wait_for(asyncio.to_thread(look), 1.5)
        return False

    async def bring(self, tab_id: str) -> None:
        """The panel slides in, with this tab in front."""
        def do():
            with contextlib.suppress(*browser.DOWN):
                self.panel.devtools.activate(tab_id)
            if self.panel.shown() is not True:
                self.panel.show()
        with contextlib.suppress(TimeoutError, OSError, RuntimeError, ValueError):
            await asyncio.wait_for(asyncio.to_thread(do), 25.0)

    # -- the ops --

    def op(self, name: str):
        return getattr(self, "_op_" + name.removeprefix("hands_"))

    @staticmethod
    def _named(req) -> str:
        name = req.get("hand")
        if not isinstance(name, str) or not _HAND.fullmatch(name):
            raise Refusal(BAD_REQUEST, "That needs the name of a hand.")
        return name

    def _hand(self, req) -> Hand:
        name = self._named(req)
        if self.hand is None or self.hand.name != name or self.hand.ended:
            raise Refusal(NO_HAND, IS_GONE)
        return self.hand

    def named(self, req) -> Hand:
        """The hand a request names, for the service's own ops about it."""
        return self._hand(req)

    def held(self, req) -> Hand:
        """The hand a request names, while the machine has the browser: for an op that acts on its page."""
        hand = self._hand(req)
        hand.touch()
        hand.may()
        return hand

    @staticmethod
    def _flag(req, key: str) -> bool:
        value = req.get(key)
        if value is not None and not isinstance(value, bool):
            raise Refusal(BAD_REQUEST, f"{key} is true or false.")
        return bool(value)

    @staticmethod
    def _ref(req, required: bool = True) -> str | None:
        ref = req.get("ref")
        if ref is None and not required:
            return None
        if not isinstance(ref, str) or not _REF.fullmatch(ref):
            raise Refusal(BAD_REQUEST, "That needs a ref from the last look at the page, like e12.")
        return ref

    async def _op_begin(self, req) -> dict:
        name, still = self._named(req), self._flag(req, "still")
        async with self._beginning:
            if self.hand is not None:
                await self.hand.end()
            if self._warming is not None and not self._warming.done():
                await asyncio.wait({self._warming})         # (not a second reading beside the first)
            guard = self.guard or await asyncio.to_thread(leaving.load)
            broken = getattr(guard, "broken", "")
            if broken != self._broken:      # said once: from then on every button is the person's
                self._broken = broken
                if broken:
                    self.log(f"the guard: {broken}")
            self.hand = Hand(name, still, self, guard)
        return {"hand": name}

    async def _op_open(self, req) -> dict:
        hand, url, trusted = self._hand(req), self._url(req.get("url")), self._flag(req, "trusted")
        return await hand.act(lambda: hand.open(url, trusted))

    async def _op_setup(self, req) -> dict:
        """Which connections are being set up with this hand (agentd's word): what `[[setup]]` eases, and nothing
        else."""
        hand, setup = self._hand(req), req.get("setup")
        if (not isinstance(setup, list) or len(setup) > 8
                or not all(isinstance(s, str) and _SERVICE.fullmatch(s) for s in setup)):
            raise Refusal(BAD_REQUEST, "setup is a list of the connections being set up.")
        hand.touch()
        hand.setup = tuple(setup)
        return {}

    @staticmethod
    def _url(value) -> str:
        try:
            good = (isinstance(value, str) and 0 < len(value) <= 8000
                    and not re.search(r"[\s\x00-\x1f\x7f]", value)
                    and urlsplit(value).scheme in ("http", "https") and bool(urlsplit(value).hostname))
        except ValueError:
            good = False
        if not good:
            raise Refusal(BAD_REQUEST, "That is not a web address I can open.")
        return value

    async def _op_look(self, req) -> dict:
        hand, find = self._hand(req), req.get("find")
        if find is not None and (not isinstance(find, str) or not find.strip() or len(find) > MAX_FIND):
            raise Refusal(BAD_REQUEST, "That needs some words to look for.")
        return await hand.act(lambda: hand.look(find))

    async def _op_click(self, req) -> dict:
        hand, ref = self._hand(req), self._ref(req)
        return await hand.act(lambda: hand.click(ref))

    async def _op_type(self, req) -> dict:
        hand, ref, text = self._hand(req), self._ref(req), req.get("text")
        add, enter = self._flag(req, "add"), self._flag(req, "enter")
        if not isinstance(text, str) or len(text) > MAX_TYPED:
            raise Refusal(BAD_REQUEST, f"That needs the text to type, at most {MAX_TYPED} characters.")
        text = _NOT_TYPED.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
        return await hand.act(lambda: hand.type(ref, text, add, enter))

    async def _op_key(self, req) -> dict:
        hand, key = self._hand(req), req.get("key")
        if not isinstance(key, str) or key not in KEYS:
            raise Refusal(BAD_REQUEST, f"That needs one of the keys {', '.join(KEYS)}.")
        return await hand.act(lambda: hand.key(key))

    async def _op_scroll(self, req) -> dict:
        hand, to, ref = self._hand(req), req.get("to"), self._ref(req, required=False)
        if to not in PLACES:
            raise Refusal(BAD_REQUEST, f"to is one of {', '.join(PLACES)}.")
        return await hand.act(lambda: hand.scroll(to, ref))

    async def _op_read(self, req) -> dict:
        hand, start = self._hand(req), req.get("start")
        if start is not None and (isinstance(start, bool) or not isinstance(start, int)
                                  or not 0 <= start <= MAX_PAGE):
            raise Refusal(BAD_REQUEST, "start is how many characters to leave out.")
        return await hand.act(lambda: hand.read(start or 0))

    async def _op_over(self, req) -> dict:
        hand, why = self._hand(req), req.get("why")
        if why not in WHYS:
            raise Refusal(BAD_REQUEST, f"why is one of {', '.join(WHYS)}.")
        hand.touch()
        hand.may()
        hand.take(why)
        return hand.state()

    async def _op_watch(self, req) -> dict:
        hand, seen, timeout = self._hand(req), req.get("seen"), req.get("timeout")
        if isinstance(seen, bool) or not isinstance(seen, int):
            raise Refusal(BAD_REQUEST, "seen is the number of the last state you know.")
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not 0 <= timeout <= WATCH_MAX_S):
            raise Refusal(BAD_REQUEST, f"timeout must be between 0 and {WATCH_MAX_S:g} seconds.")
        hand.touch()
        return await hand.watch(seen, float(timeout))

    async def _op_end(self, req) -> dict:
        name, hand = self._named(req), self.hand
        if hand is not None and hand.name == name:
            await hand.end()
            if self.hand is hand:       # new hands may have begun meanwhile
                self.hand = None
        return {}
