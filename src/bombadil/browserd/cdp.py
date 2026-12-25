"""One lasting Chrome DevTools Protocol connection to one tab, over `bombadil.ws`.

The page's websocket address comes from the debugging port's `/json` list (the service reads it through
`browser.DevTools`; this module only speaks over it). A `Session` sends a command and waits for the answer
with the same `id`, passes the events it is told about to the service, and says what went wrong in three kinds
of exception the service turns into sentences: `Gone` (the tab or the browser closed the connection),
`Timeout` (the page did not answer: a dialog open, a hung script) and `Failed` (the page said no; `.transient`
when it was only mid-navigation, `.what` when it is one of the few things a caller has to tell apart).

A frame of another site runs in a process of its own, and Chromium speaks for it in a session of its own. The
hands (hands.py) ask for those sessions "flattened": they share this one connection, and every message of
theirs carries a `sessionId`. A call takes it as `sid`, and an event of a child goes to `on_child`, never to
`on_event`: a frame's "navigated" must not be taken for the page's. A caller that asked for no child sessions
gets none.

Nothing here says what a page's text is or what a command's answer held: errors carry a kind and a CDP code, never
the page's words, so they can be logged.
"""

import asyncio
import json
from urllib.parse import urlsplit

from .. import ws

EVALUATE_S = 10.0
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
# What Chromium says while a page is being replaced under a script: asking again a moment later works.
_TRANSIENT = ("context was destroyed", "cannot find context", "cannot find default execution context",
              "inspected target navigated or closed")
# Most failures share the code -32000, so the words are the only thing that tells them apart. They are
# Chromium's own.
DETACHED, NO_NODE, NO_BOX = "detached", "no_node", "no_box"
NO_CONTEXT, NO_SESSION = "no_context", "no_session"
_WHAT = (("detached from document", DETACHED), ("no node with given id", NO_NODE),
         ("could not find node", NO_NODE), ("no node found", NO_NODE),
         ("does not belong to the document", NO_NODE), ("box model", NO_BOX), ("content quads", NO_BOX),
         ("does not have a layout object", NO_BOX), ("find context", NO_CONTEXT),
         ("execution context", NO_CONTEXT), ("session with given id", NO_SESSION))


class CdpError(Exception):
    """Base of the three below; `str()` is a kind, not anything a page said."""


class Gone(CdpError):
    """The connection to the tab closed: the tab was closed or the browser went away."""


class Timeout(CdpError):
    """The page did not answer in time."""


class Failed(CdpError):
    def __init__(self, kind: str, transient: bool = False, what: str = ""):
        super().__init__(kind)
        self.transient = transient
        self.what = what


def _failed(error: dict) -> Failed:
    text = str(error.get("message", "")).lower()
    return Failed(f"cdp {error.get('code')}", transient=any(t in text for t in _TRANSIENT),
                  what=next((kind for words, kind in _WHAT if words in text), ""))


def local_address(tab: dict) -> str | None:
    """The websocket address of a tab in the debugging port's list, only when it is on this computer."""
    address = tab.get("webSocketDebuggerUrl")
    try:
        return address if isinstance(address, str) and urlsplit(address).hostname in LOCAL_HOSTS else None
    except ValueError:
        return None


class Session:
    """Use `Session.open(...)`. `on_event(session, method, params)` is called (on the loop) for each event of
    the page, `on_child(session, sid, method, params)` for each event of a flattened child session,
    `on_closed(session)` once when the connection ends for any reason but `close()`."""

    def __init__(self, tab_id: str, sock: ws.WebSocket, on_event, on_child=None, on_closed=None):
        self.tab_id = tab_id
        self.sock = sock
        self.on_event = on_event
        self.on_child = on_child
        self.on_closed = on_closed
        self.closed = False
        self._next = 0
        self._pending: dict[int, asyncio.Future] = {}
        self._sending: set[asyncio.Task] = set()
        self._reader = asyncio.create_task(self._read())

    @classmethod
    async def open(cls, tab_id: str, url: str, on_event, timeout: float = 5.0, on_child=None, on_closed=None,
                   limit: int = ws.MAX_MESSAGE) -> "Session":
        """Connect to the tab's websocket and ask for its navigation events. Raises ws.WebSocketError when it
        will not connect, `Gone` or `Timeout` when it connected and then did not answer. `limit` is the
        longest answer it takes: a caller that asks for the whole of a large page needs more than the
        default."""
        sock = await ws.connect(url, timeout=timeout, limit=limit)
        session = cls(tab_id, sock, on_event, on_child, on_closed)
        try:
            await session.call("Page.enable", timeout=timeout)
        except BaseException:
            await session.close()
            raise
        return session

    async def _read(self) -> None:
        try:
            while True:
                raw = await self.sock.recv()
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if isinstance(msg.get("id"), int):
                    future = self._pending.pop(msg["id"], None)
                    if future is not None and not future.done():
                        future.set_result(msg)
                elif isinstance(msg.get("method"), str):
                    params = msg.get("params")
                    params = params if isinstance(params, dict) else {}
                    if "sessionId" not in msg:
                        self.on_event(self, msg["method"], params)
                    elif self.on_child is not None:
                        self.on_child(self, msg["sessionId"], msg["method"], params)
        except (ws.WebSocketError, OSError):
            pass
        finally:
            ended = not self.closed      # by the other side: `close()` sets it first
            self.closed = True
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(Gone("closed"))
            self._pending.clear()
            if ended and self.on_closed is not None:
                self.on_closed(self)

    def _ask(self, method: str, params: dict | None, sid: str | None) -> tuple[int, asyncio.Future, str]:
        self._next += 1
        rid = self._next
        future = asyncio.get_running_loop().create_future()
        self._pending[rid] = future
        msg = {"id": rid, "method": method, "params": params or {}}
        if sid is not None:
            msg["sessionId"] = sid
        return rid, future, json.dumps(msg)

    @staticmethod
    def _result(msg: dict) -> dict:
        error = msg.get("error")
        if isinstance(error, dict):
            raise _failed(error)
        result = msg.get("result")
        return result if isinstance(result, dict) else {}

    async def call(self, method: str, params: dict | None = None, timeout: float | None = None,
                   sid: str | None = None) -> dict:
        """One command; its `result` object. Raises Gone, Timeout or Failed. `sid`: the child session it is
        for."""
        timeout = EVALUATE_S if timeout is None else timeout
        if self.closed:
            raise Gone("closed")
        rid, future, text = self._ask(method, params, sid)
        try:
            await self.sock.send(text)
            msg = await asyncio.wait_for(future, timeout)
        except ws.WebSocketError:
            raise Gone("closed") from None
        except TimeoutError:
            raise Timeout(method) from None
        finally:
            self._pending.pop(rid, None)
        return self._result(msg)

    def burst(self, calls: list[tuple[str, dict]], sid: str | None = None) -> list[asyncio.Future]:
        """Several commands that belong together, such as the three parts of a press: once this returns they
        all go out, in order, whatever becomes of the caller (a press cut in two would leave the button down).
        Gives a future for each answer; one nobody waits for is no error."""
        if self.closed:
            raise Gone("closed")
        asked = [self._ask(method, params, sid) for method, params in calls]
        for _rid, future, _text in asked:
            # Looked at, so that an answer nobody waits for is never reported as lost.
            future.add_done_callback(lambda f: f.cancelled() or f.exception())
        task = asyncio.ensure_future(self._send_all([text for _rid, _future, text in asked]))
        self._sending.add(task)
        task.add_done_callback(self._sending.discard)
        return [future for _rid, future, _text in asked]

    async def _send_all(self, texts: list[str]) -> None:
        for text in texts:
            try:
                await self.sock.send(text)
            except ws.WebSocketError:
                return      # the reader sees the end of the connection too, and answers what is pending

    async def evaluate(self, expression: str, timeout: float | None = None, context: int | None = None,
                       sid: str | None = None, wait: bool = False):
        """The value of an expression, by value. The expressions are the service's own (overlay.py,
        handpage.py). `context`: the world it runs in, the page's own when not given; `wait`: it is a promise,
        wait for it."""
        timeout = EVALUATE_S if timeout is None else timeout
        params = {"expression": expression, "returnByValue": True, "silent": True, "userGesture": False,
                  "awaitPromise": wait, "timeout": int(timeout * 1000)}
        if context is not None:
            params["contextId"] = context
        out = await self.call("Runtime.evaluate", params, timeout + 1, sid)
        if "exceptionDetails" in out:
            raise Failed("script")
        result = out.get("result")
        return result.get("value") if isinstance(result, dict) else None

    async def close(self) -> None:
        self.closed = True
        self._reader.cancel()
        try:
            await self.sock.close()
        except (ws.WebSocketError, OSError):
            pass
        await asyncio.gather(self._reader, *self._sending, return_exceptions=True)
