"""One tab the browser hands are on: its frames, where a thing on it is, the machine's own input, and when it
is quiet.

`HandTab` is a DevTools connection of the hands' own to one tab (the reading half of the service has another),
with what hands.py needs of a page: the listener and the overlay in every frame (`handpage.py`), a point on
which a press lands on a given element, the element's surroundings for the guard, marked mouse, wheel and key
events, and a wait until the page has settled after an act. It decides nothing: who holds the browser, what
may be pressed and what is said are hands.py's.

Why it is shaped this way (measured on Chromium 159):

- A frame of another site is a process of its own with a session of its own. It has to be asked for the
  listener, for what is in it and for a hit test; the machine's input always goes to the page's session, which
  reaches every frame.
- `DOM.getContentQuads` and `Input.*` count from the window, `DOM.getNodeForLocation` from the top of the
  document.
- A page's dialog (`alert`, `confirm`) stops the page: nothing that asks it anything is answered until the
  dialog is. So every question here is raced against a dialog opening, and says `Asked` when one does.
- A new frame or page is held (`waitForDebuggerOnStart`) until the listener is in it, and always let go after.
- The three parts of a press go out in one go (`cdp.Session.burst`): the button never stays down.
- Every input of the machine's is let go by one pair of functions of hands.py: `clear` is waited for right before
  it and may call it off, `sent` hears of it right after, and nothing comes in between.
- Where a page goes is told apart by how it began. A page asks for it first (`Page.frameRequestedNavigation`, also
  from a frame of another site), what we ask for is known, and what begins with neither is the browser's own
  Reload, Back or address bar. Only a page's `history.back()` looks the same as the Back button from here (the
  listener can tell the two apart).
- The bar lies over the foot of the browser's window, and Chromium does not know. What is down there is brought up
  while anything round it can still scroll.
"""

import asyncio
import contextlib
import json
import re
import time
from dataclasses import dataclass, field, replace

from ..connect.protocol import one_line
from . import cdp, handpage

LIMIT = 96 << 20            # the accessibility tree of a page of 2,500 elements is 3.3 MB
OPEN_S = 5.0                # a page that is there answers the first question within this
CALL_S = 8.0
STUCK_S = 1.5               # and after one question it did not answer the next are not waited for as long
PRESS_S = 3.0               # a press whose page never answers (it is busy) has landed all the same
BEGUN_S = 1.5               # a request that starts later than this after an act is the page's own business,
ANSWER_S = 2.5              # and one that takes longer than this is a page that listens, not one that loads
SETTLE_S = 8.0              # an act waits this long for what it began, then says the page is still at it
FAR_S = 1e7                 # how far ahead the machine's keys are stamped: handpage's listener looks for it
STARTED_S = 0.05            # a page's own wish to go somewhere is heard before it goes, or this soon after
REQUESTED_S = 3.0           # and one that has led nowhere by then has nothing to do with what comes later
FOOT_PX = 110               # the bar, with its row and its line, covers about this much of the window's foot
GROUP = "bombadil-hands"
# Requests that say nothing about whether the page has finished what a press began.
_NOT_WAITED_FOR = {"EventSource", "WebSocket", "Media", "Ping", "Image", "Font", "Prefetch", "Preflight",
                   "Manifest", "CSPViolationReport", "TextTrack"}
NAMED = 160                 # characters of a thing's name in a look
# A number in a name: "12", "(3)", "1,204", "0:28".
_NUMBER = re.compile(r"\(?\d[\d.,:]*\)?")
# What there are many of on a page, told apart by what is in them.
_MANY = {"row", "cell", "gridcell", "listitem", "option", "treeitem", "article"}
# What is called by the words in it, some of which may come and go as the mouse does.
_OPEN = {"generic", "link", "option", "gridcell", "treeitem"}


class Asked(Exception):
    """The page opened a dialog, so it answers nothing until somebody answers the dialog."""


class Stale(Exception):
    """The element is not on the page any more."""


class Covered(Exception):
    """A press there would land on something else, or nowhere."""


@dataclass(frozen=True)
class El:
    """An element as a look at the page knew it: the session and frame it is in, and Chromium's number for
    it."""
    sid: str | None
    frame: str
    backend: int
    role: str = ""                  # "" when no look has named it
    name: str = ""
    of: "El | None" = None          # a label that is pressed in the place of this

    @property
    def place(self) -> tuple:
        """Which element it is, whatever it was called."""
        return self.sid, self.frame, self.backend


@dataclass
class Spot:
    """Where a press on an element lands: a point and the element's box in the window, and what is under the
    point. The point is where the machine's input goes, counted from what the screen shows; `drawn` is the
    same for what is drawn on the page, which is somewhere else when the page is zoomed with two fingers."""
    el: El
    x: float
    y: float
    box: dict
    object: str                     # the element itself, in our own world
    hit: str                        # what is under the point: the element or something inside it
    control: str = ""               # the button, link or box that a press there presses
    about: dict = field(default_factory=dict)
    off: tuple[float, float] = (0.0, 0.0)       # from the page's window to the part of it the screen shows
    other: bool = False             # it is called something else than in the look that named it

    @property
    def drawn(self) -> dict:
        dx, dy = self.off
        return {"x": round(self.x + dx, 2), "y": round(self.y + dy, 2),
                "box": {**self.box, "x": self.box["x"] + dx, "y": self.box["y"] + dy}}


def _centre(q) -> tuple[float, float]:
    return sum(q[0::2]) / 4, sum(q[1::2]) / 4


def _area(q) -> float:
    return abs(sum(q[i] * q[(i + 3) % 8] - q[(i + 2) % 8] * q[i + 1] for i in range(0, 8, 2))) / 2


def _word(node: dict, key: str) -> str:
    return one_line((node.get(key) or {}).get("value"), NAMED)


def words_in(node: dict, by: dict) -> str:
    """The words in a thing of the accessibility tree."""
    words, todo = [], [node]
    while todo and len(words) < 60:
        at = todo.pop()
        if (at.get("role") or {}).get("value") in ("StaticText", "image", "img") and not at.get("ignored"):
            words.append(_word(at, "name"))
            continue
        todo.extend(by[k] for k in reversed(at.get("childIds") or []) if k in by)
    return one_line(" ".join(w for w in words if w), NAMED)


def called(node: dict, by: dict) -> str:
    """What a look calls a thing that has no role: its name, else the words in it."""
    return _word(node, "name") or words_in(node, by)


def _in_order(some: list[str], all_: list[str]) -> bool:
    rest = iter(all_)
    return bool(some) and all(word in rest for word in some)


def _mapper(content, w: float, h: float):
    """A point of a frame's own window -> the point of the page round it, through the four corners of the
    frame's content (so that a frame that is scaled or turned is right too)."""
    x1, y1, x2, y2, x3, y3, x4, y4 = content

    def to(x, y):
        u, v = x / max(w, 1), y / max(h, 1)
        return ((1 - u) * (1 - v) * x1 + u * (1 - v) * x2 + u * v * x3 + (1 - u) * v * x4,
                (1 - u) * (1 - v) * y1 + u * (1 - v) * y2 + u * v * y3 + (1 - u) * v * y4)
    return to


class HandTab:
    """Use `HandTab.open(...)`. `tell(tab, what, data)` is called on the loop for what happens on the page:
    "heard" (the listener's message), "leaving" (the page is about to go somewhere it did not ask to),
    "navigated", "left" (a frame whose elements are gone; None is all of them), "dialog" (one opened),
    "answered" (it is closed), "kin" (a page opened from this one has moved) and "gone" (the tab or the browser
    went away)."""

    def __init__(self, tab_id: str, own: bool, mark: float, still: bool, tell):
        self.id = tab_id
        self.own = own                      # opened by the hands, not one of the person's
        self.mark = mark
        self.still = still
        self.tell = tell
        self.s: cdp.Session | None = None
        self.main = ""                      # the page's own frame
        # child session -> (its parent's session, its frame)
        self.parents: dict[str, tuple[str | None, str]] = {}
        self.held = False                   # the overlay is to be on the page
        self.quiet = False                  # the person has it: only what they press is of interest
        self.gone = False
        self.stuck: set[str | None] = set()     # the sessions whose last question had no answer in time
        self.url = self.title = ""
        self.loader = ""                    # the browser's own number of the page that is there, new for each
        self.dialog: dict | None = None
        self.touched = False                # something was pressed, typed or turned (hands.py sets it back)
        self.kin: set[str] = set()          # pages opened from this one
        self._asked = asyncio.Event()       # a dialog is open
        self._wake = asyncio.Event()
        # (what) -> awaited right before any input of the machine's, and may raise: is the browser still ours?
        self.clear = None
        self.sent = None                    # (what, key) -> told right after it has gone out
        self.worlds: dict[tuple[str | None, str], int] = {}     # our own world in each frame, by its number
        self._requested = -REQUESTED_S      # when the page itself last asked to go somewhere
        self._ours = False                  # we did
        self._starts: dict[str, dict] = {}  # where the page is on its way to -> how that began
        self._within: dict | None = None    # the same for an address inside the page
        self._tasks: set[asyncio.Task] = set()
        self.begin()

    @classmethod
    async def open(cls, tab_id: str, address: str, own: bool, mark: float, still: bool, tell) -> "HandTab":
        """Connect, put the listener in every frame and learn which frames there are. Raises what cdp and ws
        raise."""
        tab = cls(tab_id, own, mark, still, tell)
        tab.s = await cdp.Session.open(tab_id, address, lambda s, m, p: tab._on(None, m, p),
                                       on_child=lambda s, sid, m, p: tab._on(sid, m, p),
                                       on_closed=tab._closed, timeout=OPEN_S, limit=LIMIT)
        try:
            await tab._start()
        except BaseException:
            await tab.s.close()
            raise
        return tab

    async def _start(self) -> None:
        tree = await self.ask("Page.getFrameTree")
        frame = tree["frameTree"]["frame"]
        self.main, self.url = frame["id"], str(frame.get("unreachableUrl") or frame.get("url") or "")
        self.loader = str(frame.get("loaderId") or "")
        await self._frames(None)
        for method, params in (("Network.enable", {"maxTotalBufferSize": 0, "maxResourceBufferSize": 0}),
                               ("Target.setDiscoverTargets",
                                {"discover": True, "filter": [{"type": "page"}]}),
                               ("Browser.setDownloadBehavior",
                                {"behavior": "default", "eventsEnabled": True})):
            with contextlib.suppress(cdp.Failed):       # each only makes the hands know more
                await self.ask(method, params)
        self.begin()
        self.failed = bool(frame.get("unreachableUrl"))

    # -- the frames --

    async def _frames(self, sid: str | None) -> None:
        """The listener into the frames of one session, now and in every page they show later."""
        # (without the second the binding is never heard)
        calls = [("Page.enable", {}), ("Runtime.enable", {}),
                 ("Runtime.addBinding", {"name": handpage.BINDING, "executionContextName": handpage.WORLD}),
                 self._script(handpage.install(self.mark, self.still))]
        if self.quiet:
            calls.append(self._script(handpage.expression("quiet")))
        calls.append(("Target.setAutoAttach",
                      {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True,
                       "filter": [{"type": "iframe"}]}))
        for answer in self.s.burst(calls, sid):
            await self._first(answer, CALL_S, sid)

    @staticmethod
    def _script(source: str) -> tuple[str, dict]:
        return "Page.addScriptToEvaluateOnNewDocument", {"source": source, "worldName": handpage.WORLD,
                                                         "runImmediately": True}

    async def _child(self, sid: str, info: dict, parent: str | None) -> None:
        try:
            if info.get("type") == "iframe":
                self.parents[sid] = (parent, str(info.get("targetId")))
                await self._frames(sid)
        finally:            # always, or the frame would never load; and never waited for, since it may hang
            with contextlib.suppress(cdp.CdpError):
                self.s.burst([("Runtime.runIfWaitingForDebugger", {})], sid)

    async def frames(self) -> list[tuple[str | None, str]]:
        """(session, frame) of every frame, the page's own first."""
        out: list[tuple[str | None, str]] = []

        def walk(sid, tree):
            out.append((sid, tree["frame"]["id"]))
            for kid in tree.get("childFrames") or []:
                walk(sid, kid)
        for sid in (None, *self.parents):
            with contextlib.suppress(cdp.Failed, cdp.Timeout):       # a frame may go while it is asked about
                walk(sid, (await self.ask("Page.getFrameTree", sid=sid))["frameTree"])
        return out

    async def world(self, frame: str, sid: str | None) -> int:
        """Our own world in a frame. Asking again gives the same one."""
        out = await self.ask("Page.createIsolatedWorld", {"frameId": frame, "worldName": handpage.WORLD},
                             sid=sid)
        return out["executionContextId"]

    # -- what the page says --

    def _spawn(self, coro) -> None:
        async def quietly():
            with contextlib.suppress(cdp.CdpError, Asked, Stale, KeyError):
                await coro
        task = asyncio.ensure_future(quietly())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _closed(self, _session) -> None:
        self.gone = True
        self._wake.set()
        self.tell(self, "gone", None)

    def _on(self, sid: str | None, method: str, p: dict) -> None:
        """Every event of the page and its frames. It must not raise: the connection's reader is what calls
        it."""
        frame = p.get("frameId")
        if method.startswith("Runtime.executionContext"):
            self._world(sid, method, p)
            return
        if method == "Runtime.bindingCalled":
            if p.get("name") == handpage.BINDING:
                with contextlib.suppress(ValueError):
                    said = json.loads(p.get("payload") or "")
                    if isinstance(said, dict) and said.get("k") == "itself":
                        for start in (*self._starts.values(), self._within):
                            if start is not None and start["back"]:
                                start["asked"] = True       # (nothing else says that a page goes back by itself)
                    elif isinstance(said, dict):
                        self.tell(self, "heard", said)
            return
        if method == "Target.attachedToTarget":
            self._spawn(self._child(str(p.get("sessionId")), p.get("targetInfo") or {}, sid))
        elif method == "Target.detachedFromTarget":
            _parent, inside = self.parents.pop(p.get("sessionId"), (None, None))
            self.stuck.discard(p.get("sessionId"))
            self._world(p.get("sessionId"), "Runtime.executionContextsCleared", p)
            if inside is not None:
                self.tell(self, "left", inside)
        elif method == "Page.frameNavigated":
            self._navigated(sid, p)
        elif method == "Page.frameDetached":
            self.tell(self, "left", frame)
        elif method == "Page.documentOpened":
            opened = (p.get("frame") or {}).get("id")
            if opened:
                self._spawn(self._dress(sid, opened))
        elif method == "Page.javascriptDialogOpening":
            self.dialog = {"type": p.get("type"), "words": str(p.get("message") or ""), "sid": sid}
            self._asked.set()
            self.tell(self, "dialog", None)
        elif method == "Page.javascriptDialogClosed":
            self.dialog = None
            self._asked.clear()
            self.tell(self, "answered", None)
        elif method == "Page.frameRequestedNavigation":     # (a frame of another site says it in its own session)
            if frame == self.main and p.get("disposition", "currentTab") == "currentTab":
                self._requested = time.monotonic()
        elif method == "Page.fileChooserOpened":
            self.chooser = True
        elif method == "Browser.downloadWillBegin":
            self.downloads += 1
        elif method in ("Target.targetCreated", "Target.targetInfoChanged", "Target.targetDestroyed"):
            self._target(method, p)
        elif method == "Inspector.targetCrashed" and sid is None:
            self._closed(None)
        elif sid is None:
            self._traffic(method, p, frame)
        self._wake.set()

    def _world(self, sid: str | None, method: str, p: dict) -> None:
        """Keeps the numbers of our own worlds, so that the last word to a page needs no question first."""
        if method == "Runtime.executionContextCreated":
            context = p.get("context") or {}
            frame = (context.get("auxData") or {}).get("frameId")
            if context.get("name") == handpage.WORLD:
                self.worlds[sid, frame] = context.get("id")
            elif sid is None and self.nav == "going" and frame != self.main:
                self._spawn(self._swapped())
            return
        gone = p.get("executionContextId")      # (None: every one of the session's)
        for key in [k for k, n in self.worlds.items() if k[0] == sid and gone in (None, n)]:
            del self.worlds[key]

    def _traffic(self, method: str, p: dict, frame) -> None:
        if method == "Network.requestWillBeSent":
            start = self._starts.get(p.get("loaderId"))
            if start is not None and start["new"] and any(
                    h.lower() == "referer" for h in (p.get("request") or {}).get("headers") or {}):
                start["asked"] = True       # the browser's own buttons and its address bar come from nowhere
            # (a frame of another site asks for its page here and gets it in a session of its own)
            if p.get("type") not in _NOT_WAITED_FOR and (p.get("type") != "Document" or frame == self.main):
                now = time.monotonic()
                if self.nav == "arrived" or now - self._since < BEGUN_S:
                    self.flying[p.get("requestId")] = now
                self.requests += 1
        elif method in ("Network.loadingFinished", "Network.loadingFailed"):
            self.flying.pop(p.get("requestId"), None)
        elif frame != self.main:
            return
        elif method == "Page.frameStartedNavigating":
            self._started(p)
        elif method == "Page.navigatedWithinDocument":
            self.url = str(p.get("url") or self.url)
            self.moved = True
            start = None
            if p.get("navigationType") != "historyApi":     # (that is the page's own script, whatever else goes on)
                start, self._within = self._within, None
            self.tell(self, "navigated", {**self._how(start), "within": True})
        elif method == "Page.frameStoppedLoading" and self.nav:
            if self.nav == "going":         # a download or a mail link
                self._starts.clear()
            self.nav = None if self.nav == "going" else "loaded"
            self._since = time.monotonic()

    def _started(self, p: dict) -> None:
        """The page begins to go somewhere. Who asked for it is known now or in a moment, long before it is there
        when the way is long."""
        kind = str(p.get("navigationType") or "")
        blank = self.url in ("", "about:blank")     # a new tab on its way to its first page
        asked = (self._ours or blank or time.monotonic() - self._requested < REQUESTED_S
                 or (kind == "reload" and self.failed))      # (the browser tries a page that failed again)
        self._ours, self._requested = False, -REQUESTED_S
        start = {"asked": asked, "back": kind.startswith("history"), "new": kind == "differentDocument"}
        if kind in ("sameDocument", "historySameDocument"):
            self._within = start
        else:
            self.nav = self.nav or "going"
            self._starts[str(p.get("loaderId"))] = start
        if not asked:
            asyncio.get_running_loop().call_later(STARTED_S, self._still_unasked, start)

    def _still_unasked(self, start: dict) -> None:
        if not self.gone and not start.get("told"):
            if time.monotonic() - self._requested < 2 * STARTED_S:
                start["asked"] = True       # (its own process said so a little later)
            how = self._how(start)
            if not how["asked"]:
                self.tell(self, "leaving", how)

    @staticmethod
    def _how(start: dict | None) -> dict:
        """How a way that has begun began, as it is told. One whose beginning was not seen began before the hands
        were there, or in the page itself."""
        if start is None:
            return {"asked": True, "back": False}
        start["told"] = True
        return {"asked": start["asked"], "back": start["back"]}

    def _arrived(self, loader) -> dict | None:
        """How the way that has just ended began. (A page the browser had kept comes back under its old number.)"""
        ways = list(self._starts)
        if not ways:
            return None
        this = loader if loader in self._starts else ways[-1]
        start = self._starts[this]
        for way in ways[:ways.index(this) + 1]:
            del self._starts[way]
        return start

    def _navigated(self, sid: str | None, p: dict) -> None:
        frame = p.get("frame") or {}
        if sid is not None or frame.get("parentId"):
            self.tell(self, "left", frame.get("id"))
            return
        self.main = str(frame.get("id") or self.main)
        self.url = str(frame.get("unreachableUrl") or frame.get("url") or "")
        self.loader = str(frame.get("loaderId") or "")
        self.failed = bool(frame.get("unreachableUrl"))
        self.title = ""
        restored = p.get("type") == "BackForwardCacheRestore"
        # (one that the browser had kept, or had drawn ahead of time, is there: nothing says that it has loaded)
        self.nav, self.moved = "loaded" if restored else "arrived", True
        self._since = time.monotonic()
        self.flying.clear()
        how = self._how(self._arrived(frame.get("loaderId")))
        if not how["asked"]:
            self.tell(self, "leaving", how)
        self.tell(self, "left", None)
        self._spawn(self._arrive(restored))
        self.tell(self, "navigated", {**how, "within": False})

    async def _swapped(self) -> None:
        """A page that the browser drew ahead of time, before the hands came (the page asked for that), takes the
        place of this one with a frame of its own, and nothing but a script world in a strange frame tells of it."""
        tree = (await self.ask("Page.getFrameTree"))["frameTree"]
        if tree["frame"]["id"] != self.main and not self.gone:
            self._navigated(None, {"frame": tree["frame"], "type": "BackForwardCacheRestore"})

    async def _arrive(self, restored: bool) -> None:
        """A new page: the listener came with it (`addScriptToEvaluateOnNewDocument`), the frame has to be
        drawn. A page the Back button brings back is as it was left, and it was left with nothing of ours in
        it."""
        frames = await self.frames() if restored else [(None, self.main)]
        for sid, frame in frames:
            await self._dress(sid, frame)

    async def _dress(self, sid: str | None, frame: str) -> None:
        world = await self.world(frame, sid)
        await self._evaluate(handpage.install(self.mark, self.still), world, sid)
        if self.quiet:
            await self._evaluate(handpage.expression("quiet"), world, sid)
        elif self.held and frame == self.main:
            await self._evaluate(handpage.expression("hold", {"up": True}), world, sid)

    def _target(self, method: str, p: dict) -> None:
        if method == "Target.targetDestroyed":
            self.kin.discard(p.get("targetId"))
            self.opened = [t for t in self.opened if t != p.get("targetId")]
            return
        info = p.get("targetInfo") or {}
        tab = info.get("targetId")
        if info.get("type") != "page" or info.get("openerId") != self.id or not tab:
            return
        if tab not in self.kin:
            self.kin.add(tab)
            self.opened.append(tab)
        if method == "Target.targetInfoChanged":
            self.tell(self, "kin", {"tab": tab, "url": str(info.get("url") or "")})

    # -- asking the page --

    async def _first(self, answer: asyncio.Future, timeout: float, sid: str | None = None) -> dict:
        """The answer to a command, unless a dialog opens first (then nothing is answered) or time runs
        out."""
        if not answer.done():
            asked = asyncio.ensure_future(self._asked.wait())
            try:
                await asyncio.wait({answer, asked}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            finally:
                asked.cancel()
        if answer.done():
            self.stuck.discard(sid)
            return cdp.Session._result(answer.result())
        if self._asked.is_set():
            raise Asked
        self.stuck.add(sid)
        raise cdp.Timeout("no answer")

    async def ask(self, method: str, params: dict | None = None, sid: str | None = None,
                  timeout: float = CALL_S) -> dict:
        """One command. Raises Asked when a dialog is open or opens before the answer."""
        if self._asked.is_set():
            raise Asked
        return await self._first(self.s.burst([(method, params or {})], sid)[0],
                                 min(timeout, STUCK_S) if sid in self.stuck else timeout, sid)

    async def _evaluate(self, expression: str, world: int, sid: str | None, wait: bool = False,
                        timeout: float = CALL_S):
        out = await self.ask("Runtime.evaluate",
                             {"expression": expression, "contextId": world, "returnByValue": True,
                                                  "silent": True, "awaitPromise": wait, "userGesture": False},
                             sid, timeout)
        if "exceptionDetails" in out:
            raise cdp.Failed("script")
        return (out.get("result") or {}).get("value")

    async def run(self, name: str, args: dict | None = None, frame: str | None = None, sid: str | None = None,
                  wait: bool = False, timeout: float = CALL_S):
        """One of handpage's CALLS in a frame (the page's own when not said). A page that is just being
        replaced is asked again a moment later."""
        for attempt in range(3):
            try:
                return await self._evaluate(handpage.expression(name, args),
                                            await self.world(frame or self.main, sid), sid, wait, timeout)
            except cdp.Failed as e:
                if not (e.transient or e.what == cdp.NO_CONTEXT) or attempt == 2:
                    raise
                await asyncio.sleep(0.12)

    async def on(self, handle: str, name: str, arg=None, sid: str | None = None, value: bool = True):
        """One of handpage's ON functions on an element. `arg` is plain data, or `Handle` for another element,
        or a tuple of them. `value=False` gives the handle of the element it answers, or None."""
        given = [{"objectId": a.id} if isinstance(a, Handle) else {"value": a}
                 for a in (arg if isinstance(arg, tuple) else (arg,))]
        out = await self.ask("Runtime.callFunctionOn", {
            "functionDeclaration": handpage.ON[name], "objectId": handle, "arguments": given,
            "returnByValue": value, "silent": True, "userGesture": False, "awaitPromise": False,
            "objectGroup": GROUP}, sid)
        if "exceptionDetails" in out:
            raise cdp.Failed("script")
        result = out.get("result") or {}
        return result.get("value") if value else result.get("objectId")

    async def handle(self, el: El) -> str:
        """The element in our own world, or Stale."""
        try:
            world = await self.world(el.frame, el.sid)
            out = await self.ask("DOM.resolveNode", {"backendNodeId": el.backend, "executionContextId": world,
                                                     "objectGroup": GROUP}, el.sid)
            return out["object"]["objectId"]
        except (cdp.Failed, KeyError):
            raise Stale from None

    async def element(self, handle: str, sid: str | None, frame: str) -> El:
        node = (await self.ask("DOM.describeNode", {"objectId": handle}, sid))["node"]
        return El(sid, frame, node["backendNodeId"])

    async def forget(self) -> None:
        """Lets go of every element the last act held on to."""
        if self.gone or self.dialog:
            return
        for sid in (None, *self.parents):
            self.s.burst([("Runtime.releaseObjectGroup", {"objectGroup": GROUP})], sid)

    async def page(self) -> dict:
        """The page's address, title and state, as it is now; the last known when it cannot say."""
        try:
            got = await self.run("page", timeout=3.0)
        except (cdp.Failed, cdp.Timeout, Asked):
            got = None
        if isinstance(got, dict):
            self.title = str(got.get("title") or "")
            if not self.failed:
                self.url = str(got.get("url") or self.url)
            return got
        return {"url": self.url, "title": self.title, "hidden": None}

    # -- where a thing is --

    async def _view(self, sid: str | None) -> tuple[dict, dict]:
        got = await self.ask("Page.getLayoutMetrics", {}, sid)
        return got["cssVisualViewport"], got["cssLayoutViewport"]

    async def _quads(self, el: El, handle: str) -> list:
        quads = []
        with contextlib.suppress(cdp.Failed):
            quads = (await self.ask("DOM.getContentQuads", {"objectId": handle}, el.sid))["quads"]
        # An element taken off the page is known for as long as anything holds on to it, and has no box.
        if not quads and not await self.on(handle, "here", None, el.sid):
            raise Stale
        return quads

    async def _shown(self, el: El, handle: str) -> tuple[list, dict] | None:
        """(the part of the element that is in its window, the window), or None when none of it is."""
        view, _ = await self._view(el.sid)
        for q in await self._quads(el, handle):
            xs = [min(max(v, 0), view["clientWidth"]) for v in q[0::2]]
            ys = [min(max(v, 0), view["clientHeight"]) for v in q[1::2]]
            cut = [z for pair in zip(xs, ys, strict=True) for z in pair]
            if _area(cut) > 1:
                return cut, view
        return None

    async def _settle_scroll(self, el: El, handle: str, moves: bool = False) -> None:
        """Until the element has stopped moving (a page that scrolls smoothly), about a second at most. The
        frames of other sites it is in are looked at too: what moves them does not move it in its own window.
        `moves` when it is certain to move, which can take a moment to begin."""
        last = None
        for i in range(20):
            now = [await self._quads(el, handle), *await self._frames_at(el.sid)]
            if now == last and (not moves or i > 5):
                return
            moves = moves and last in (None, now)
            last = now
            await asyncio.sleep(0.05)

    async def _frames_at(self, sid: str | None) -> list:
        """Where the frames of other sites round a session's frame are, each in the window it is in."""
        at = []
        while sid is not None:
            parent, frame = self.parents.get(sid, (None, None))
            if frame is None:
                break
            with contextlib.suppress(cdp.Failed, KeyError):
                owner = (await self.ask("DOM.getFrameOwner", {"frameId": frame}, parent))["backendNodeId"]
                at.append((await self.ask("DOM.getContentQuads", {"backendNodeId": owner}, parent))["quads"])
            sid = parent
        return at

    async def _under(self, x: float, y: float, view: dict, sid: str | None) -> dict:
        try:
            return await self.ask("DOM.getNodeForLocation", {
                "x": round(x + view["pageX"]), "y": round(y + view["pageY"]),
                "includeUserAgentShadowDOM": False}, sid)
        except cdp.Failed:
            raise Covered from None

    async def _hit(self, el: El, handle: str, x: float, y: float, view: dict) -> str:
        """The handle of what is under a point of the element's window when it is the element, something in it
        or its label; Covered when it is anything else. The words on a web component's button belong to the
        component, not to the button in its shadow root, and are named as what is under the point: there the
        shadow root is asked what is on top."""
        under = await self._under(x, y, view, el.sid)
        if under.get("backendNodeId") == el.backend:
            return handle
        if under.get("frameId") not in (None, el.frame):
            raise Covered
        try:
            other = await self.handle(El(el.sid, el.frame, under["backendNodeId"]))
        except Stale:
            raise Covered from None
        at = {"x": x + view.get("offsetX", 0), "y": y + view.get("offsetY", 0)}
        held = await self.on(handle, "holds", (Handle(other), at), el.sid)
        if not held:
            raise Covered
        if held == "root":
            return handle
        if el.role == "generic" and not await self.on(handle, "bare", Handle(other), el.sid):
            raise Covered               # a row that opens a mail is pressed beside the buttons in it
        return other

    async def _outward(self, sid: str | None, points: list, view: dict) -> tuple[list, dict]:
        """Points of a frame's window as points of the page's, one session at a time, and the page's window.
        The first of them has to land on the frame at every step: something may lie over the frame and not
        over anything inside it."""
        while sid is not None:
            parent, frame = self.parents.get(sid, (None, None))
            if frame is None:
                raise Stale
            try:
                owner = (await self.ask("DOM.getFrameOwner", {"frameId": frame}, parent))["backendNodeId"]
                model = (await self.ask("DOM.getBoxModel", {"backendNodeId": owner}, parent))["model"]
                box = model["content"]
            except (cdp.Failed, KeyError):
                raise Stale from None
            _, layout = await self._view(sid)
            to = _mapper(box, layout["clientWidth"], layout["clientHeight"])
            points = [to(x, y) for x, y in points]
            view, _ = await self._view(parent)
            x, y = points[0]
            if not (0 <= x <= view["clientWidth"] and 0 <= y <= view["clientHeight"]):
                raise Covered
            if (await self._under(x, y, view, parent)).get("backendNodeId") != owner:
                raise Covered
            sid = parent
        return points, view

    async def _spot(self, el: El, handle: str) -> Spot:
        shown = await self._shown(el, handle)
        if shown is None:
            raise Covered
        q, view = shown
        cx, cy = _centre(q)
        # The middle, then a little to each side: a badge or a sticker over the middle leaves the rest to
        # press.
        places = [(cx, cy)] + [((cx + q[i]) / 2, (cy + q[i + 1]) / 2) for i in range(0, 8, 2)]
        for x, y in places:
            try:
                hit = await self._hit(el, handle, x, y, view)
                break
            except Covered:
                continue
        else:
            raise Covered
        corners = [(q[i], q[i + 1]) for i in range(0, 8, 2)]
        ((px, py), *ends), view = await self._outward(el.sid, [(x, y), *corners], view)
        xs, ys = [e[0] for e in ends], [e[1] for e in ends]
        return Spot(el, round(px, 2), round(py, 2),
                    {"x": min(xs), "y": min(ys), "w": max(xs) - min(xs), "h": max(ys) - min(ys)}, handle, hit,
                    off=(view.get("offsetX", 0), view.get("offsetY", 0)))

    async def locate(self, el: El, scroll: bool = True) -> Spot:
        """Where a press on the element lands, scrolling it into the window first. Raises Stale or Covered."""
        handle = await self.handle(el)
        try:
            return await self._brought(el, handle, scroll)
        except Covered:                 # a tick box that is drawn by its label: the label is what is pressed
            label = await self.on(handle, "label", None, el.sid, value=False)
            if not label:
                raise
        return await self._brought(replace(await self.element(label, el.sid, el.frame), of=el), label, scroll)

    async def _brought(self, el: El, handle: str, scroll: bool) -> Spot:
        with contextlib.suppress(Covered):
            spot = await self._spot(el, handle)
            if scroll and await self._lift(el, handle, spot):
                await self._settle_scroll(el, handle, moves=not self.still)
                spot = await self._spot(el, handle)
            return spot
        if not scroll:
            raise Covered
        await self.on(handle, "reveal", {"still": self.still}, el.sid)
        await self._settle_scroll(el, handle)
        with contextlib.suppress(cdp.Failed):       # the frames round it too: a script in one cannot
            await self.ask("DOM.scrollIntoViewIfNeeded", {"objectId": handle}, el.sid)
        return await self._spot(el, handle)

    async def is_other(self, el: El) -> bool:
        """Is the element called something else now than in the look that named it? A page that fills the same
        rows with other mails or files keeps the element and changes what it is about. A number alone may have
        gone on by itself ("Like 12", "Resend in 28 s"), unless it is what tells this one from the others. And
        a row or a card that says the same and more is the same one: its buttons come up under the mouse, and
        may lie over its date."""
        if not el.role:
            return False
        try:
            which = {"backendNodeId": el.backend}
            node = (await self.ask("Accessibility.getPartialAXTree", {**which, "fetchRelatives": False},
                                   el.sid))["nodes"][0]
            now = _word(node, "name")
            if el.role == "generic" and not now:        # named by the words in it
                nodes = (await self.ask("Accessibility.queryAXTree", which, el.sid))["nodes"]
                now = called(nodes[0], {n["nodeId"]: n for n in nodes})
        except (cdp.Failed, KeyError, IndexError):
            return False                                # nobody can say; the guard still looks at it
        if now == el.name:
            return False
        if el.role in _OPEN:
            has, had = now.split(), el.name.split()
            if _in_order(had, has) or (_in_order(has, had) and 2 * len(has) >= len(had)):
                return False
        bare = [" ".join(_NUMBER.sub(" ", name).split()) for name in (now, el.name)]
        if bare[0] != bare[1] or not any(ch.isalpha() for ch in bare[0]):
            return True
        role, _name, above = await self._accessible(which, el.sid)
        return (role in _MANY or any(role in _MANY for role, _ in above)
                or bool(await self.on(await self.handle(el), "twin", None, el.sid)))

    async def _lift(self, el: El, handle: str, spot: Spot) -> bool:
        """Scrolls what is under the bar up from there, by as much as it takes and not more; True when it moved.
        The page scrolls before a box on it does. What does not move (it is fixed there, or this is the end of
        the page) is pressed where it is."""
        height = (await self._view(None))[0]["clientHeight"]
        foot, bottom = height - min(FOOT_PX, height / 4), spot.box["y"] + spot.box["h"]
        if bottom <= foot or (spot.box["h"] > height / 2 and spot.y <= foot):
            return False
        window = (await self._view(el.sid))[0]["clientHeight"]      # some of it may be below the window still
        below = max((max(q[1::2]) for q in await self._quads(el, handle)), default=0) - window
        most = left = min(bottom + max(0, below) - foot + 6, spot.box["y"] - 8)
        round_it, at = [(handle, el.sid)], el
        with contextlib.suppress(Stale):            # the frames it is in, the outermost first
            while at.frame != self.main:
                at = El(*await self._round(at.sid, at.frame))
                round_it.insert(0, (await self.handle(at), at.sid))
        for thing, sid in round_it:
            if left >= 1:
                with contextlib.suppress(cdp.Failed):
                    left -= await self.on(thing, "lift", {"by": left, "still": self.still}, sid)
        return left < most

    async def look_round(self, spot: Spot) -> None:
        """Fills in whether it is still what the look said, and what a press at the spot would press, as the
        guard is told it (leaving.Target)."""
        sid = spot.el.sid
        spot.other = await self.is_other(spot.el.of or spot.el)
        spot.control = await self.on(spot.hit, "control", None, sid, value=False) or spot.object
        spot.about = await self.about(spot.control, sid, spot.el.frame)

    async def about(self, handle: str, sid: str | None, frame: str, item: bool = True) -> dict:
        """What the guard is told of a control (leaving.Target). `item`: also of the line of a menu or a list that Enter
        would choose while the keyboard stays on this."""
        own = sid, frame
        about = await self.on(handle, "about", None, sid) or {}
        about["role"], name, above = await self._accessible({"objectId": handle}, sid)
        about["name"] = name or str(about.pop("text", "") or "")
        about.pop("text", None)
        while len(above) < 8 and frame != self.main:      # the frames it is in, by the page's names
            try:
                sid, frame, owner = await self._round(sid, frame)
                _role, name, more = await self._accessible({"backendNodeId": owner}, sid)
            except Stale:
                break
            above += [("Iframe", name), *more]
        about["above"] = tuple(above[:8])
        if about.pop("item", False) and item:
            line = await self.on(handle, "item", None, own[0], value=False)
            if line:
                about["item"] = await self.about(line, *own, item=False)
        return about

    async def _round(self, sid: str | None, frame: str) -> tuple[str | None, str, int]:
        """(session, frame, element) of what holds a frame: the element in the page round it."""
        parent, inside = self.parents.get(sid, (None, None))
        if inside == frame:
            sid = parent
        try:
            owner = (await self.ask("DOM.getFrameOwner", {"frameId": frame}, sid))["backendNodeId"]
            # The frame that element is in: of the session's frames the one whose world will have it.
            tree = (await self.ask("Page.getFrameTree", sid=sid))["frameTree"]
        except (cdp.Failed, KeyError):
            raise Stale from None
        todo = [tree]
        while todo:
            at = todo.pop(0)
            here = at["frame"]["id"]
            with contextlib.suppress(Stale):
                if here != frame:
                    await self.handle(El(sid, here, owner))
                    return sid, here, owner
            todo += at.get("childFrames") or []
        raise Stale

    async def waiting(self, el: El) -> El | None:
        """The button that waits for the person as the page has it now: `el`, or the one drawn in its place."""
        out = await self.ask("Runtime.evaluate", {
            "expression": handpage.expression("waiting"), "contextId": await self.world(el.frame, el.sid),
            "silent": True, "objectGroup": GROUP}, el.sid)
        handle = (out.get("result") or {}).get("objectId")
        return None if handle is None else await self.element(handle, el.sid, el.frame)

    async def outermost(self, el: El) -> str:
        """The element of the page's own document that an element is, or is in: a frame, when it is in one."""
        while el.frame != self.main:
            el = El(*await self._round(el.sid, el.frame))
        return await self.handle(el)

    async def _accessible(self, which: dict, sid: str | None) -> tuple[str, str, list[tuple[str, str]]]:
        """(role, name, the ones round it, nearest first) as a screen reader is told them."""
        def word(node, key):
            return " ".join(str((node.get(key) or {}).get("value") or "").split())
        try:
            nodes = (await self.ask("Accessibility.getPartialAXTree", {**which, "fetchRelatives": True},
                                    sid))["nodes"]
        except (cdp.Failed, KeyError):
            return "", "", []
        if not nodes:
            return "", "", []
        by = {n.get("nodeId"): n for n in nodes}
        me, above, at = nodes[0], [], by.get(nodes[0].get("parentId"))
        while at is not None and len(above) < 8:
            role = word(at, "role")
            if not at.get("ignored") and role not in ("", "generic", "none", "InlineTextBox"):
                above.append((role, word(at, "name")[:200]))
            at = by.get(at.get("parentId"))
        role = "" if me.get("ignored") else word(me, "role")
        return role or "generic", word(me, "name")[:200], above

    async def active(self) -> tuple[str, str | None, str] | None:
        """(handle, session, frame) of what has the keyboard, looked for through frames and shadow roots; None
        when it is only the page itself."""
        sid, frame = None, self.main
        root = await self._document(frame, sid)
        found = None
        for _ in range(24):
            at = await self.on(root, "active", None, sid, value=False)
            if not at:
                return found
            node = (await self.ask("DOM.describeNode", {"objectId": at, "depth": 0, "pierce": True},
                                   sid))["node"]
            name = str(node.get("nodeName") or "").upper()
            if name in ("IFRAME", "FRAME") and node.get("frameId"):
                found = (at, sid, frame)
                frame = node["frameId"]
                sid = next((s for s, (_p, f) in self.parents.items() if f == frame), sid)
                root = await self._document(frame, sid)
                continue
            if name in ("BODY", "HTML") and not await self._editable(at, sid):
                return found
            found = (at, sid, frame)
            shadow = next((r for r in node.get("shadowRoots") or []
                           if r.get("shadowRootType") != "user-agent"), None)
            if shadow is None:
                return found
            root = await self.handle(El(sid, frame, shadow["backendNodeId"]))
        return found

    async def focused(self, handle: str, el: El) -> bool:
        """Does what is typed go into this box? Its own document cannot say: the editable body of a frame is
        what has the keyboard there also while the keys go to another box of the page. So it is looked for
        from the top."""
        on = await self.active()
        return (on is not None and on[1:] == (el.sid, el.frame)
                and bool(await self.on(handle, "focused", Handle(on[0]), el.sid)))

    async def _document(self, frame: str, sid: str | None) -> str:
        out = await self.ask("Runtime.evaluate", {"expression": "document", "objectGroup": GROUP,
                                                  "contextId": await self.world(frame, sid)}, sid)
        return out["result"]["objectId"]

    async def _editable(self, handle: str, sid: str | None) -> bool:
        return (await self.on(handle, "kind", None, sid))["kind"] == "rich"

    # -- the machine's own input, marked --

    async def _put(self, what: str, calls: list[tuple[str, dict]], key: str = "") -> list[asyncio.Future]:
        """The one way out for the machine's input: whether the browser is still the machine's is asked right
        before, and nothing is waited for between that and the going out."""
        if self.clear is not None:
            await self.clear()
        if what == "words" and self._asked.is_set():
            raise Asked                     # they would wait for the dialog and go in after it
        self.touched = True
        answers = self.s.burst(calls)
        if self.sent is not None:
            self.sent(what, key)
        return answers

    async def _sent(self, what: str, calls: list[tuple[str, dict]], timeout: float = PRESS_S,
                    key: str = "") -> None:
        """Events that go out together. Every answer is waited for a little: a page that is busy, that opened
        a dialog or that is being replaced has been given them all the same."""
        for answer in await self._put(what, calls, key):
            try:
                await self._first(answer, timeout)
            except (cdp.Failed, cdp.Timeout, Asked):
                return

    async def hover(self, x: float, y: float) -> None:
        """The mouse goes there, as it does before any press: what a page does about that is done before the
        judging."""
        touched = self.touched
        await self._sent("move", [("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y,
                                                                "tangentialPressure": self.mark})], 1.0)
        self.touched = touched              # that alone may be done twice

    async def aim(self, spot: Spot) -> None:
        """Tells the page's listener what the next press is for."""
        await self.on(spot.control, "aim", (Handle(spot.object), Handle(spot.hit)), spot.el.sid)

    async def press(self, spot: Spot) -> bool:
        """False when the page put something else there just before it came: then the page was not pressed."""
        at = {"x": spot.x, "y": spot.y, "tangentialPressure": self.mark}
        await self._sent("press", [
            ("Input.dispatchMouseEvent", {"type": "mouseMoved", **at}),
            ("Input.dispatchMouseEvent", {"type": "mousePressed", **at, "button": "left", "buttons": 1,
                                          "clickCount": 1, "force": 0.5}),
            ("Input.dispatchMouseEvent", {"type": "mouseReleased", **at, "button": "left", "clickCount": 1})])
        if self.stuck & {None, spot.el.sid}:
            return True
        with contextlib.suppress(cdp.CdpError, Asked):      # (no answer: it went somewhere, so it was pressed)
            return await self.run("slipped", None, spot.el.frame, spot.el.sid) is not True
        return True

    async def wheel(self, x: float, y: float, dy: float) -> None:
        await self._sent("wheel", [("Input.dispatchMouseEvent",
                                    {"type": "mouseWheel", "x": x, "y": y, "deltaX": self.mark, "deltaY": dy,
                                     "tangentialPressure": self.mark})], 1.5)

    async def key(self, key: str, code: str, number: int, text: str = "", modifiers: int = 0) -> None:
        base = {"key": key, "code": code, "windowsVirtualKeyCode": number, "nativeVirtualKeyCode": number,
                "modifiers": modifiers, "timestamp": time.time() + FAR_S}
        down = {"type": "keyDown", "text": text, "unmodifiedText": text} if text else {"type": "rawKeyDown"}
        await self._sent("key", [("Input.dispatchKeyEvent", {**base, **down}),
                                 ("Input.dispatchKeyEvent", {**base, "type": "keyUp"})], key=code)

    async def insert(self, text: str) -> None:
        """Words into whatever has the keyboard. No key is pressed, so there is nothing to mark."""
        answer = (await self._put("words", [("Input.insertText", {"text": text})]))[0]
        await self._first(answer, min(CALL_S, STUCK_S) if None in self.stuck else CALL_S)

    async def navigate(self, url: str) -> dict:
        if self.clear is not None:
            await self.clear()
        self._ours = True
        if self.sent is not None:
            self.sent("page", "")
        try:
            got = await self.ask("Page.navigate", {"url": url}, timeout=30.0)
        except cdp.Failed:
            self._ours = False
            raise
        self._ours = False          # (it began before it was answered; one that never did is no licence for the next)
        return got

    async def choosers(self, on: bool) -> None:
        """While the machine presses, a file chooser is caught and not shown. Never longer: the person's own
        press on "Attach" has to open theirs."""
        for sid in (None, *self.parents):
            with contextlib.suppress(cdp.CdpError, Asked):
                await self.ask("Page.setInterceptFileChooserDialog", {"enabled": on}, sid, 2.0)

    async def answer_dialog(self, accept: bool = True) -> None:
        sid = (self.dialog or {}).get("sid")
        with contextlib.suppress(cdp.CdpError):
            await self.s.call("Page.handleJavaScriptDialog", {"accept": accept}, 3.0, sid)
        self.dialog = None
        self._asked.clear()

    # -- after an act --

    def begin(self) -> None:
        """What happens from now on is what the next act did."""
        self.nav: str | None = None         # None, "going", "arrived" or "loaded": the page being replaced
        self.moved = False                  # the address changed, with or without a new page
        self.failed = False                 # what is shown is the browser's own "no such page"
        self.flying: dict = {}              # requests with no answer yet -> when they began
        self.requests = 0
        self._since = time.monotonic()      # what the page asks for soon after this is waited for
        self.downloads = 0
        self.chooser = False
        self.opened: list[str] = []         # pages opened from this one, oldest first

    @property
    def loading(self) -> bool:
        """Is a page on its way, or an answer the page asked for?"""
        now = time.monotonic()
        return self.nav in ("going", "arrived") or any(now - t < ANSWER_S for t in self.flying.values())

    async def watch(self, frames: list[tuple[str | None, str]]) -> None:
        for sid, frame in frames:
            with contextlib.suppress(cdp.Failed):
                await self.run("watch", frame=frame, sid=sid)

    async def settled(self, frames: list[tuple[str | None, str]] = (), grace: float = 0.12,
                      quiet: float = 0.25, most: float | None = None) -> tuple[str, int]:
        """Waits until the page has done what an act began: no page on its way, no answer it asked for
        outstanding, nothing drawn anew for `quiet`. Gives ("settled", "busy", "asked", "file" or "tab", how
        much changed)."""
        deadline = time.monotonic() + (SETTLE_S if most is None else most)
        await self._pause(grace)
        changed = 0
        while True:
            if self.gone:
                raise cdp.Gone("closed")
            if self.dialog:
                return "asked", changed
            if self.chooser:
                return "file", changed
            if self.opened:
                return "tab", changed
            left = deadline - time.monotonic()
            if left <= 0:
                return "busy", changed
            if not self.loading:
                changed, busy = await self._calm(frames, quiet, min(1.5, left))
                if not (self.loading or changed < 0 or self.dialog or self.chooser or self.opened):
                    return "settled", changed      # (or it never stops changing)
                changed = max(changed, 0)
                if busy:
                    continue
            await self._pause(0.1)

    async def _calm(self, frames, quiet: float, most: float) -> tuple[int, bool]:
        """(how much changed in the frames since `watch`, are they still changing), or (-1, True) when the
        page was replaced while it was asked."""
        total, busy = 0, False
        for sid, frame in dict.fromkeys([(None, self.main), *frames]):
            try:
                got = await self.run("calm", {"ms": int(quiet * 1000), "most": int(most * 1000)}, frame, sid,
                                     wait=True, timeout=most + 1)
            except Asked:
                return 0, True
            except (cdp.Failed, cdp.Timeout):
                if frame == self.main:
                    return -1, True
                continue        # a frame that went away with the press
            if isinstance(got, dict):
                total += int(got.get("n") or 0)
                busy = busy or bool(got.get("busy"))
            quiet = min(quiet, 0.05)    # the others were quiet meanwhile
        return total, busy

    async def _pause(self, seconds: float) -> None:
        self._wake.clear()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._wake.wait(), seconds)

    # -- letting go --

    async def hush(self) -> None:
        """The person has it: from now on only what they press is heard, on this page and the next ones."""
        self.quiet, self.held = True, False
        for sid in (None, *self.parents):
            with contextlib.suppress(cdp.CdpError, Asked):
                await self.ask(*self._script(handpage.expression("quiet")), sid, 2.0)

    async def close_later(self, most: float) -> None:
        """As `close`, for a page that waits for an answer: it takes nothing off itself until it has one."""
        self.quiet, self.held = True, False
        until = time.monotonic() + most
        try:
            while self.dialog and not self.gone and time.monotonic() < until:
                await self._pause(until - time.monotonic())
        finally:
            await self.close()

    async def close(self) -> None:
        """Takes everything of ours off the page and lets go of the tab. The word to go is the first thing that is
        sent, to every world of ours at once and with no question before it: a page that is busy just now finds it
        when it is free again, whether or not anybody still waits. The connection is closed whatever happens."""
        self.held = False
        if self.s is None:
            return
        tasks = list(self._tasks)
        try:
            for task in tasks:
                task.cancel()               # (nothing may draw the frame again after the word to go)
            answers = []
            if not self.gone:
                with contextlib.suppress(cdp.CdpError):
                    answers = self._off()
            if answers and not self.dialog:
                await asyncio.wait(answers, timeout=2.0)
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await self.s.close()

    def _off(self) -> list[asyncio.Future]:
        off = handpage.expression("off", {"mark": self.mark})
        calls: dict[str | None, list] = {}
        for (sid, _frame), world in self.worlds.items():
            calls.setdefault(sid, []).append(("Runtime.evaluate", {
                "expression": off, "contextId": world, "returnByValue": True, "silent": True,
                "userGesture": False}))
        return [answer for sid, some in calls.items() for answer in self.s.burst(some, sid)]


@dataclass(frozen=True)
class Handle:
    """An element, as the argument of a function called on another."""
    id: str
