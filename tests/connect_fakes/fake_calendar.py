"""A calendar server for tests: files behind links, over HTTP/1.1 on one localhost port.

The driver asks for `https` addresses at a real-looking host and refuses anything else, so nothing in it is switched
off for a test: it is given this server's `door`, a transport that takes every request, whatever host it is for, to
the server here, in the clear. What the driver sees is a real answer over a real socket.

A test puts a file behind a link (`put`), a redirect (`redirect`) or a status (`status`), and breaks things on purpose:
`offline` is a network that is not there, `hold` an answer that does not come until it is released, `cut` one that ends
in the middle. `asked` has the address of every request, so a test can say what was asked for and how often.

`READER` is a stand-in for `python -m bombadil.connect.ics`: it speaks the same two lines and reads a file of JSON
instead of iCalendar (`calendar_file`), so that a test of the driver says exactly what a look found. The links are put
together at run time and are obviously nobody's.
"""

import asyncio
import gzip
import json
import sys

import httpx

NOON = 1_789_992_000.0           # Monday 2026-09-21 12:00 UTC
KEY = "private-" + "0" * 32          # the shape of a key, and nobody's


def link(name: str = "work", host: str = "calendar.example.com") -> str:
    return f"https://{host}/{name}/{KEY}/basic.ics"


def google_link(calendar_id: str = "alex%40acme.example", key: str = KEY) -> str:
    return f"https://calendar.google.com/calendar/ical/{calendar_id}/{key}/basic.ics"


def event(n: int = 1, connection: str = "calendar:c1", start: float = NOON + 3600, **more) -> dict:
    return {"ref": f"{connection}/{n:016x}", "title": f"Meeting {n}", "start": start, "end": start + 1800,
            "all_day": False, "first_day": None, "last_day": None, "due": False, "place": "", "people": [], "guests": 0,
            "answer": "", "free": False, "call": None, "url": None, "alarm": None, "notes": "", **more}


def calendar_file(*events: dict, name: str = "Work", busy_only: bool = False, **more) -> bytes:
    """What `READER` reads: the answer it is to give, after a line like the one Google changes at every request. Without
    `until` it says what the real reader says of a file that is whole: that it has everything to the window's end."""
    return b"DTSTAMP:20260921T120000Z\r\n" + json.dumps(
        {"name": name, "events": list(events), "busy_only": busy_only, "dropped": 0, **more}).encode()


# The stand-in: header line, then the file. "do" in the file has it misbehave, and it notes each run in the file that
# READER_NOTES names, with the header it was given.
READER_SOURCE = r"""
import json, os, sys, time
header = json.loads(sys.stdin.buffer.readline())
body = sys.stdin.buffer.read().split(b"\r\n", 1)[-1]
notes = os.environ.get("READER_NOTES")
if notes:
    with open(notes, "a") as f:
        f.write(json.dumps({"header": header, "size": len(body), "cwd": os.getcwd(), "path": sys.path}) + "\n")
try:
    said = json.loads(body)
except ValueError:
    print(json.dumps({"ok": False, "error": "not_a_calendar"}))
    sys.exit(0)
do = said.pop("do", "")
if do == "hang":
    print("half an answer", flush=True)
    time.sleep(30)
if do == "die":
    print("Traceback: " + body.decode(), file=sys.stderr)
    os.kill(os.getpid(), 9)
if do == "babble":
    print("not json")
elif do in ("too_big", "internal"):
    print(json.dumps({"ok": False, "error": do}))
elif do == "flood":
    while True:
        sys.stdout.write("x" * 65536)
else:
    print(json.dumps({"ok": True, "result": {"until": header["end"], **said}}))
"""
READER = [sys.executable, "-c", READER_SOURCE]


class Door(httpx.AsyncBaseTransport):
    """Takes a request for any https host to the fake, and writes down what it was for."""

    def __init__(self, server: "FakeCalendar"):
        self.server = server
        self._inner = httpx.AsyncHTTPTransport()

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.server.asked.append(str(request.url))
        self.server.heads.append(dict(request.headers))
        if self.server.offline:
            raise httpx.ConnectError(f"no way to {request.url}", request=request)
        there = httpx.Request("GET", f"http://127.0.0.1:{self.server.port}/", headers={
            **request.headers, "x-asked": str(request.url)}, extensions=request.extensions)
        return await self._inner.handle_async_request(there)

    async def aclose(self) -> None:
        pass     # one door for every look: each look closes its client, and the server closes each connection


class FakeCalendar:
    def __init__(self):
        self.files: dict[str, tuple[int, dict, bytes]] = {}
        self.asked: list[str] = []
        self.heads: list[dict] = []
        self.offline = False
        self.cut = False
        self.port = 0
        self.held = asyncio.Event()
        self.held.set()
        self.door = Door(self)
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> "FakeCalendar":
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def stop(self) -> None:
        self.held.set()
        self._server.close()

    # -- what is behind a link --

    def put(self, address: str, body: bytes, status: int = 200, packed: bool = False, **headers) -> None:
        head = {k.replace("_", "-"): v for k, v in headers.items()}
        if packed:
            body, head["content-encoding"] = gzip.compress(body), "gzip"
        self.files[address] = (status, head, body)

    def status(self, address: str, status: int, **headers) -> None:
        self.put(address, b"<html>nothing here</html>", status, **headers)

    def redirect(self, address: str, there: str | None, status: int = 302) -> None:
        self.put(address, b"", status, **({"location": there} if there is not None else {}))

    def hold(self) -> None:
        self.held.clear()

    def release(self) -> None:
        self.held.set()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode("latin-1")
            asked = next(ln.split(": ", 1)[1] for ln in head.split("\r\n") if ln.lower().startswith("x-asked: "))
            await self.held.wait()
            status, headers, body = self.files.get(asked, (404, {}, b"no such calendar"))
            lines = [f"HTTP/1.1 {status} Whatever", f"Content-Length: {len(body)}", "Connection: close",
                     *(f"{k}: {v}" for k, v in headers.items())]
            writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
            writer.write(body[:len(body) // 2] if self.cut else body)
            await writer.drain()
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
