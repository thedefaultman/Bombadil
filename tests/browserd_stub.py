"""A stand-in for browserd.sock: the `hands_*` ops as the browser service answers them, and nothing more.

Everything on agentd's side of the hands (the broker, the tools, the row "You have the browser", what the next turn
is told) is tested against this, so those tests need neither the real service nor a browser. It is
tests/connect_agentd_stub.py with the one thing this service has and the others do not: a hand, with a state that a
long call (`hands_watch`) waits on. The ops, their arguments, the act answer and the state have the shapes of
browserd/hands.py, and a request with an argument the service does not take is refused, as it refuses it.

What a page says and what the person does is a test's to script: `answer`, `fail` and `delay` for an op, and
`takes`, `did`, `wants`, `presses`, `closes` and `restart` for what happens in the browser meanwhile. An act that is
delayed is under way: its `doing` is said when it starts, and the person's taking the browser ends it with "taken",
as in the service.

It runs in a thread of its own, so agentd's event loop, a blocking client and the test can all use it at once. What a
test says is done when the call returns.
"""

import asyncio
import json
import re
import threading
from pathlib import Path

import pytest

from bombadil import paths

ARGS = {"hands_begin": {"hand", "still"}, "hands_open": {"hand", "url", "trusted"}, "hands_look": {"hand", "find"},
        "hands_setup": {"hand", "setup"},
        "hands_click": {"hand", "ref"}, "hands_type": {"hand", "ref", "text", "add", "enter"},
        "hands_key": {"hand", "key"}, "hands_scroll": {"hand", "to", "ref"}, "hands_read": {"hand", "start"},
        "hands_over": {"hand", "why"}, "hands_watch": {"hand", "seen", "timeout"}, "hands_end": {"hand"}}
# The service's other ops the broker asks (service.ARGS): `gate` and `hands_take` name the hand, `exposed` names nothing.
OTHERS = {"gate": {"hand"}, "hands_take": {"hand", "pattern", "into", "url"}, "exposed": set()}
ACTS = ("hands_open", "hands_look", "hands_click", "hands_type", "hands_key", "hands_scroll", "hands_read")
HANDED = ("signin", "code", "puzzle", "pay", "file", "shared", "dialog")
MOMENT = 0.02       # an act takes this long, so that a watch can hear what it is before it is over
_HAND = re.compile(r"[a-f0-9]{8,64}")


class No(Exception):
    def __init__(self, code: str, sentence: str):
        super().__init__(sentence)
        self.code = code


class Hand:
    """One hand's state, as `State` in browserd/hands.py."""

    def __init__(self, name: str, still):
        self.name, self.still = name, still
        self.seq, self.holder, self.why = 1, "machine", None
        self.doing = self.wants = self.page = None
        self.did: list[dict] = []
        self.own = False
        self.news = asyncio.Event()

    def changed(self) -> None:
        self.seq += 1
        news, self.news = self.news, asyncio.Event()
        news.set()

    def state(self) -> dict:
        return {"seq": self.seq, "holder": self.holder, "why": self.why, "doing": self.doing, "wants": self.wants,
                "page": self.page, "did": list(self.did), "untrusted": True}


def page(url: str = "https://example.com/settings", title: str = "Settings") -> dict:
    return {"url": url, "title": title, "host": url.split("://", 1)[-1].split("/", 1)[0]}


class StubBrowserd:
    def __init__(self, path):
        self.path = Path(path)
        self.requests: list[dict] = []     # what was asked of it, as sent, in order (not the watches)
        self.watches: list[dict] = []
        self.hand: Hand | None = None
        self.ended: list[str] = []         # hands that were told to end, or were replaced
        self.page = page()                 # what is in front of the person when a hand first looks
        self.text = 'button e1 "Generate token"\ntext e2 "Name"'
        self.links: list[str] = []
        self.names = {"e1": "Generate token", "e2": "Name"}    # ref -> what the element is called
        self.results: dict[str, object] = {}     # op -> what is laid over the answer, or a function of the request
        self.errors: dict[str, tuple[str, str]] = {}   # op -> (sentence, code)
        self.delays: dict[str, object] = {}      # op -> seconds an act takes, or "hang"
        self.watching = 0                        # watches being held just now
        self.quiet = False                       # takes connections and never says anything
        self.connections = 0
        self._writers: list[asyncio.StreamWriter] = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    # -- what a test says --

    def answer(self, op: str, **over) -> None:
        """What the next answers to `op` have besides the usual."""
        self.results[op] = over
        self.errors.pop(op, None)

    def stop_at(self, op: str, why: str, button: str = "") -> None:
        """The act is held back: a button that is the person's, or something that hands them the browser."""
        self.answer(op, done=False, stop={"why": why, "button": button})

    def fail(self, op: str, sentence: str, code: str = "page") -> None:
        self.errors[op] = (sentence, code)

    def delay(self, op: str, seconds) -> None:
        self.delays[op] = seconds

    def asked(self, op: str) -> list[dict]:
        return [r for r in list(self.requests) + list(self.watches) if r.get("op") == op]

    def ops(self) -> list[str]:
        return [r["op"] for r in list(self.requests)]

    def takes(self, why: str = "took", at: dict | None = None) -> None:
        """The person takes the browser."""
        self._now(self._take, why, at)

    def did(self, *entries: dict) -> None:
        """What the person did with it since."""
        def fn():
            self.hand.did = [*self.hand.did, *entries][-12:]
            last = next((e for e in reversed(entries) if e["kind"] == "page"), None)
            if last is not None:
                self.hand.page = page(last["url"], last["title"])
            self.hand.changed()
        self._now(fn)

    def presses(self) -> None:
        """They press the button the pointer waits on."""
        def fn():
            self.hand.wants, self.hand.holder, self.hand.why = None, "person", "pressed"
            self.hand.changed()
        self._now(fn)

    def sets(self, **state) -> None:
        """Any other change of the state."""
        def fn():
            for k, v in state.items():
                setattr(self.hand, k, v)
            self.hand.changed()
        self._now(fn)

    def restart(self) -> None:
        """The service started again: it knows no hand, and every connection is gone."""
        def fn():
            hand, self.hand = self.hand, None
            if hand is not None:
                hand.changed()
            self._hang_up()
        self._now(fn)

    def hang_up(self) -> None:
        self._now(self._hang_up)

    # -- running --

    def start(self) -> "StubBrowserd":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        assert self._ready.wait(5), "the stub browser service did not start"
        return self

    def stop(self) -> None:
        if self._loop is not None and self._thread is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._thread.join(5)
        self._loop = None
        self.path.unlink(missing_ok=True)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        server = loop.run_until_complete(asyncio.start_unix_server(self._serve, path=str(self.path), limit=1 << 20))
        self._loop = loop
        self._ready.set()
        try:
            loop.run_forever()
        finally:
            server.close()
            for w in list(self._writers):
                w.close()
            pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
            for t in pending:
                t.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()

    def _now(self, fn, *args) -> None:
        """Do it in the stub's own loop, and wait until it is done."""
        done, wrong = threading.Event(), []

        def run():
            try:
                fn(*args)
            except Exception as e:  # noqa: BLE001 - raised again in the test
                wrong.append(e)
            done.set()
        self._loop.call_soon_threadsafe(run)
        assert done.wait(5), "the stub browser service is stuck"
        if wrong:
            raise wrong[0]

    def _hang_up(self) -> None:
        for w in list(self._writers):
            w.close()
        self._writers.clear()

    def _take(self, why: str, at: dict | None = None) -> None:
        self.hand.holder, self.hand.why, self.hand.doing = "person", why, None
        if at is not None:
            self.hand.page = at
        self.hand.changed()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self._writers.append(writer)
        jobs = set()
        try:
            while line := await reader.readline():
                req = json.loads(line)
                (self.watches if req.get("op") == "hands_watch" else self.requests).append(req)
                if not self.quiet:
                    job = asyncio.ensure_future(self._reply(req, writer))     # (an end is heard while an act runs)
                    jobs.add(job)
                    job.add_done_callback(jobs.discard)
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            for job in jobs:
                job.cancel()       # whoever asked has hung up
            if writer in self._writers:
                self._writers.remove(writer)
            writer.close()

    async def _reply(self, req: dict, writer: asyncio.StreamWriter) -> None:
        try:
            reply = {"id": req.get("id"), "ok": True, "result": await self._do(req)}
        except No as e:
            reply = {"id": req.get("id"), "ok": False, "error": str(e), "code": e.code}
        writer.write((json.dumps(reply) + "\n").encode())

    # -- the ops --

    async def _do(self, req: dict):
        op = req.get("op")
        given = {k: v for k, v in req.items() if k not in ("id", "op")}
        if op == "exposed" and not given:
            return {"exposed": False, **self.results.get(op, {})}
        takes = {**ARGS, **OTHERS}
        if op not in takes or set(given) - takes[op] or not isinstance(given.get("hand"), str) \
                or not _HAND.fullmatch(given["hand"]):
            raise No("bad_request", "That is not something the browser service does.")
        if op == "hands_begin":
            return await self._begin(given)
        if op == "hands_end":
            return await self._end(given["hand"])
        hand = self.hand
        if hand is None or hand.name != given["hand"]:
            raise No("no_hand", "Those hands are not on the browser any more.")
        if op == "gate":
            return {"signin": True, "sure": True, "closed": False, "cursor": None, "url": "https://example.com/signin",
                    **self.results.get(op, {})}
        if op == "hands_take":
            if op in self.errors:
                raise No(self.errors[op][1], self.errors[op][0])
            return {"stored": True, "url": "https://example.com/", **self.results.get(op, {})}
        if op == "hands_watch":
            return await self._watch(hand, given.get("seen", 0), given.get("timeout", 0))
        if op == "hands_setup":
            hand.setup = list(given["setup"])
            return {}
        if op == "hands_over":
            if op in self.errors:
                raise No(self.errors[op][1], self.errors[op][0])
            if hand.holder == "person":
                raise No("taken", "The person has the browser.")
            self._take(given["why"])
            return hand.state()
        return await self._act(hand, op, given)

    async def _begin(self, given: dict) -> dict:
        if "hands_begin" in self.errors:
            raise No(self.errors["hands_begin"][1], self.errors["hands_begin"][0])
        if self.delays.get("hands_begin"):
            await asyncio.sleep(3600 if self.delays["hands_begin"] == "hang" else self.delays["hands_begin"])
        if self.hand is not None:
            await self._end(self.hand.name)
        self.hand = Hand(given["hand"], given.get("still", False))
        return {"hand": given["hand"]}

    async def _end(self, name: str) -> dict:
        self.ended.append(name)
        if self.hand is not None and self.hand.name == name:
            hand, self.hand = self.hand, None
            hand.holder, hand.doing, hand.wants = "nobody", None, None
            hand.changed()
        return {}

    async def _watch(self, hand: Hand, seen: int, timeout: float) -> dict:
        self.watching += 1
        try:
            async with asyncio.timeout(timeout):
                while hand.seq == seen:
                    await hand.news.wait()
        except TimeoutError:
            pass
        finally:
            self.watching -= 1
        if hand.holder != "nobody" and self.hand is not hand:
            raise No("no_hand", "Those hands are not on the browser any more.")
        return hand.state()

    async def _act(self, hand: Hand, op: str, given: dict) -> dict:
        verb = op.removeprefix("hands_")
        if hand.holder == "person":
            raise No("taken", "The person has the browser.")
        if op == "hands_open":
            hand.page, hand.own = page(given["url"], "A page"), True
        elif op == "hands_look" and hand.page is None:
            hand.page = dict(self.page)
        elif hand.page is None:
            raise No("no_tab", "There is no page open.")
        name = self.names.get(given.get("ref"), "") if op != "hands_key" else given["key"]
        hand.doing = {"verb": verb, "name": name, "host": hand.page["host"]}
        hand.changed()
        try:
            await self._under_way(hand, self.delays.get(op, MOMENT))
        finally:
            if hand.doing is not None:
                hand.doing = None
                hand.changed()
        if op in self.errors:
            raise No(self.errors[op][1], self.errors[op][0])
        out = {"done": True, "page": hand.page, "own": hand.own, "happened": [], "stop": None, "untrusted": True}
        if op == "hands_look":
            out.update(text=self.text, links=self.links)
        elif op == "hands_read":
            out.update(text=self.text, left=0)
        over = self.results.get(op, {})
        out.update(over(given) if callable(over) else over)
        hand.page, stop = out["page"], out["stop"]
        if stop is not None and stop["why"] in HANDED:
            self._take(stop["why"])
        elif stop is not None:
            hand.wants = stop["button"] or "this button"
            hand.changed()
        return out

    @staticmethod
    async def _under_way(hand: Hand, seconds) -> None:
        """The act takes this long, unless the person takes the browser or the hand is ended."""
        try:
            async with asyncio.timeout(3600 if seconds == "hang" else seconds or None):
                while seconds and hand.holder == "machine":
                    await hand.news.wait()
        except TimeoutError:
            pass
        if hand.holder == "person":
            raise No("taken", "The person has the browser.")
        if hand.holder == "nobody":
            raise No("no_hand", "Those hands are not on the browser any more.")


@pytest.fixture
def browserd_paths(home, monkeypatch):
    """Where the browser service would be, under the test's own directory: nothing here may reach for the real one.
    Nothing is listening there."""
    monkeypatch.setenv("BOMBADIL_BROWSERD_SOCKET", str(home / "run" / "browserd.sock"))
    return paths.browserd_socket()


@pytest.fixture(name="browserd")
def browserd_service(browserd_paths):
    """A stub browser service on the socket agentd looks for."""
    stub = StubBrowserd(browserd_paths).start()
    yield stub
    stub.stop()
