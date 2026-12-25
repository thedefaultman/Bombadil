"""The client of browserd.sock: blocking for callers that are not in an event loop (agentd's worker threads,
which run the Slack setup recipe, and the CLI), and `ask` for the ones that are (agentd's hands broker,
browserd/tools.py). It is `connect/client.py` with this service's socket and words.

Three ways in. `request(op, timeout, **args)` is one call on a connection of its own, `notify(op, **args)` is
the same for a poke that must not cost anything (it gives up in 0.3 s and never raises), and `await ask(op,
timeout, **args)` is one call from the event loop. `Connection` keeps one socket for several blocking calls.

Why it is shaped this way:

- Two exceptions and no others. `BrowserdUnavailable` says the service was not there or stopped answering: its
  text is always "The browser service is not running." and the technical reason is in `.detail`.
  `BrowserdError` says the service answered and said no: its text is the service's own sentence, and `.code`
  is one of the codes in browserd/service.py. `.asked` on the first tells a service that was never reached
  from one that took the request and then went quiet, which may have done it: for a click that is the
  difference that matters. `.went` on the second is the same for the hands: what of the act had been done
  when it was stopped (the person took the browser just after the press), None when nothing had.
- A call that times out closes its connection, so a late answer can never be taken for the answer to a later
  call.
- One call at a time on a connection, so an answer is matched by its `id` alone (a counter).
- Nothing here retries, and nothing here blocks past the time it was given: the timeout is for the whole call,
  not for each read. A call to the browser can be slow (opening a page may start the browser), so the default
  is longer than the connection service's.
- `ask` has no thread. The hands' watch is a call that waits for up to half a minute, and one is open for as
  long as a hand is out: in a thread it could not be called off, and an agentd that is told to stop would wait
  for it. Here a cancel closes the socket at once and leaves nothing behind.
- `wait` and `hands_watch` have an argument that is a length of time, and the wire calls it `timeout`, which
  here is the client's own limit. A caller says how long the service waits as `seconds=`; the client sends it
  as `timeout` and, unless the caller gave one, allows the call that much and a margin.
"""

import asyncio
import json
import socket
import threading
import time

from .. import paths

DOWN = "The browser service is not running."
CONNECT_SECONDS = 2.0
CALL_SECONDS = 30.0
NOTIFY_SECONDS = 0.3
WAIT_MARGIN_SECONDS = 5.0
WAITING_OPS = ("wait", "hands_watch")   # the ops that are told how long the service itself may wait
MAX_LINE = 32 << 20          # an answer is at most this: a service that sends more is not one to listen to


class BrowserdUnavailable(Exception):
    """The service was not there, or went quiet or away: what it would have said is not known."""

    def __init__(self, detail: str = "", asked: bool = False):
        super().__init__(DOWN)
        self.detail = detail
        self.asked = asked       # the request had gone out by then, so it may have been done


class BrowserdError(Exception):
    """The service answered, and the answer was no: str() is its sentence, `.code` says why. `.went` is what the
    hands had done all the same, {"kind": "click", "type" or "key", "name": what it was on}, or None. The name is
    the page's; what was typed is never in it."""

    def __init__(self, sentence: str, code: str = "error", went: dict | None = None):
        super().__init__(sentence)
        self.code = code
        self.went = went


def _encode(msg: dict) -> bytes:
    """One request line, as text rather than \\u escapes; a lone surrogate cannot be written as text, so that
    one request is written escaped and the service says what is wrong with it."""
    try:
        return (json.dumps(msg, allow_nan=False, ensure_ascii=False) + "\n").encode()
    except UnicodeEncodeError:
        return (json.dumps(msg, allow_nan=False) + "\n").encode()


def _wire(op: str, timeout: float | None, args: dict) -> tuple[dict, float | None]:
    """The request's arguments as the service takes them, and the client's own limit for the call."""
    if op in WAITING_OPS and "seconds" in args:
        args = dict(args)
        seconds = args.pop("seconds")
        args["timeout"] = seconds
        if timeout is None and isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
            timeout = seconds + WAIT_MARGIN_SECONDS
    return args, timeout


def _result(msg: dict):
    """What an answer line holds: the result, or `BrowserdError` for a no."""
    if msg.get("ok") is True:
        return msg.get("result")
    went = msg.get("went")
    raise BrowserdError(str(msg.get("error") or "The browser service could not do that."),
                        str(msg.get("code") or "error"), went if isinstance(went, dict) else None)


class Connection:
    """One connection to browserd.sock. Calls on it are one at a time (from any thread); after a failure it is
    closed and every later call says `BrowserdUnavailable`."""

    def __init__(self, path=None, timeout: float = CALL_SECONDS):
        self.timeout = timeout
        self._buffer = b""
        self._next_id = 0
        self._lock = threading.Lock()
        self._sock: socket.socket | None = None
        target = str(path or paths.browserd_socket())
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.settimeout(min(timeout, CONNECT_SECONDS))
            sock.connect(target)
        except (OSError, ValueError) as e:   # ValueError: a path too long for a socket
            sock.close()
            raise BrowserdUnavailable(f"{type(e).__name__}: {e}") from None
        self._sock = sock

    def request(self, op: str, timeout: float | None = None, **args):
        """One call: the result, `BrowserdError` for a no, `BrowserdUnavailable` for no answer within
        `timeout` seconds (the connection's own timeout when not given)."""
        args, timeout = _wire(op, timeout, args)
        with self._lock:
            sock = self._sock
            if sock is None:
                raise BrowserdUnavailable("the connection is closed")
            self._next_id += 1
            rid = self._next_id
            try:
                line = _encode({**args, "id": rid, "op": op})
            except (TypeError, ValueError):
                raise BrowserdError("That request cannot be sent.", "bad_request") from None
            deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
            asked = False
            try:
                sock.settimeout(max(0.001, deadline - time.monotonic()))
                asked = True     # from the first byte: what a send that failed got through is not known
                sock.sendall(line)
                while True:
                    msg = self._read(sock, deadline)
                    if msg.get("id") == rid or (msg.get("id") is None and "ok" in msg):
                        break   # an answer with no id is the service refusing a line it could not read
            except BrowserdUnavailable as e:
                self._drop()
                e.asked = asked
                raise
            except TimeoutError:
                self._drop()
                raise BrowserdUnavailable(f"no answer to {op} in time", asked) from None
            except OSError as e:
                self._drop()
                raise BrowserdUnavailable(f"{type(e).__name__}: {e}", asked) from None
        return _result(msg)

    def close(self) -> None:
        with self._lock:
            self._drop()

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def _drop(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        self._buffer = b""

    def _read(self, sock: socket.socket, deadline: float) -> dict:
        """One line of JSON as an object, waiting until `deadline` (TimeoutError past it). A line that is not
        JSON, or an object, is a service that cannot be believed."""
        while b"\n" not in self._buffer:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError
            sock.settimeout(left)
            chunk = sock.recv(1 << 16)
            if not chunk:
                raise BrowserdUnavailable("the service closed the connection")
            self._buffer += chunk
            if len(self._buffer) > MAX_LINE and b"\n" not in self._buffer:
                raise BrowserdUnavailable("the service sent a line that is too long")
        line, _, self._buffer = self._buffer.partition(b"\n")
        return _object(line)


def _object(line: bytes) -> dict:
    """One answer line as an object; anything else is a service that cannot be believed."""
    try:
        msg = json.loads(line)
    except (ValueError, RecursionError):
        raise BrowserdUnavailable("the service sent something that is not JSON") from None
    if not isinstance(msg, dict):
        raise BrowserdUnavailable("the service sent something that is not an object")
    return msg


def request(op: str, timeout: float | None = None, **args):
    """One call on a connection of its own. `timeout` is for connecting and for the whole call together: what
    connecting used is not given again to the wait for the answer."""
    _, limit = _wire(op, timeout, args)
    limit = CALL_SECONDS if limit is None else limit
    deadline = time.monotonic() + limit
    with Connection(timeout=limit) as conn:
        return conn.request(op, max(0.001, deadline - time.monotonic()), **args)


def notify(op: str, **args) -> bool:
    """Tell the service something and do not care to hear back: gives up in NOTIFY_SECONDS and never raises.
    True when the service answered yes."""
    try:
        request(op, NOTIFY_SECONDS, **args)
    except (BrowserdUnavailable, BrowserdError):
        return False
    return True


async def ask(op: str, timeout: float | None = None, **args):
    """One call from the event loop, on a connection of its own and with no thread. `timeout` is for
    connecting and for the whole call together, as `request`'s is, and the exceptions are the same two.
    Cancelling it closes the socket at once."""
    args, limit = _wire(op, timeout, args)
    limit = CALL_SECONDS if limit is None else limit
    try:
        line = _encode({**args, "id": 1, "op": op})
    except (TypeError, ValueError):
        raise BrowserdError("That request cannot be sent.", "bad_request") from None
    writer: asyncio.StreamWriter | None = None
    asked = False
    try:
        async with asyncio.timeout(limit):
            async with asyncio.timeout(min(limit, CONNECT_SECONDS)):
                reader, writer = await asyncio.open_unix_connection(str(paths.browserd_socket()),
                                                                    limit=MAX_LINE)
            asked = True
            writer.write(line)
            await writer.drain()
            while True:
                raw = await reader.readline()
                if not raw.endswith(b"\n"):
                    raise BrowserdUnavailable("the service closed the connection")
                msg = _object(raw)
                if msg.get("id") == 1 or (msg.get("id") is None and "ok" in msg):
                    break   # an answer with no id is the service refusing a line it could not read
    except BrowserdUnavailable as e:
        e.asked = asked
        raise
    except TimeoutError:
        raise BrowserdUnavailable(f"no answer to {op} in time", asked) from None
    except (OSError, ValueError) as e:   # ValueError: an answer over MAX_LINE, or a path no socket can have
        raise BrowserdUnavailable(f"{type(e).__name__}: {e}", asked) from None
    finally:
        if writer is not None:
            writer.transport.abort()   # not close(): a call that was called off sends nothing more
    return _result(msg)
