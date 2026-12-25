"""A place for the browser hands to work in: the real service on a real socket, a real headless Chromium
showing local pages, and somebody to stand in for the person.

The person is a second DevTools connection to the same tab: what it sends is trusted input like a real
mouse's, without the mark the machine's own input carries, which is all the hands have to go by. There is no
Hyprland here, so whether the mouse has moved is judged by the page's own numbers unless a test gives the
stage a `cursor` of its own. """

import contextlib
import threading
import time

import pytest

from bombadil import browser, hypr
from bombadil.browserd import client as browserd
from bombadil.browserd import handpage, leaving, service

from . import chromium
from .runner import FakeConnect, ServiceThread
from .stage import until

HAND = "ab12cd34ef56ab78"
# What of the hands is on a page. The overlay's shadow root is closed, so a test sees what a page can: the
# host element.
HOSTS = f"document.querySelectorAll('{handpage.TAG}').length"
OVERLAY = """(function () {
  var h = document.querySelector('bombadil-hands');
  if (!h) return null;
  return {open: h.matches(':popover-open'), events: getComputedStyle(h).pointerEvents};
})()"""


class FakePanel:
    """The browser panel, always on the screen until a test puts it away."""

    def __init__(self, devtools):
        self.devtools = devtools
        self.hypr = hypr.Hyprland()             # not available in a test
        self.on_screen: bool | None = None      # None: nobody can say, as without Hyprland
        self.showed = 0

    def shown(self):
        return self.on_screen

    def show(self):
        self.showed += 1


class Person(chromium.Cdp):
    """What a person does to a page, with unmarked events: a second DevTools connection to its tab."""

    def move(self, x: float, y: float) -> None:
        self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)

    def wheel(self, x: float, y: float, dy: float = 80) -> None:
        self.call("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=dy)

    def key(self, key: str, code: str = "", number: int = 0, text: str = "") -> None:
        base = {"key": key, "code": code or f"Key{key.upper()}",
                "windowsVirtualKeyCode": number or ord(key[0].upper())}
        down = {"type": "keyDown", "text": text} if text else {"type": "rawKeyDown"}
        self.call("Input.dispatchKeyEvent", **base, **down)
        self.call("Input.dispatchKeyEvent", type="keyUp", **base)

    def middle(self, selector: str) -> tuple[float, float]:
        r = self.evaluate(f"(function(){{var r=document.querySelector({selector!r}).getBoundingClientRect();"
                          "return [r.left + r.width / 2, r.top + r.height / 2]})()")
        return r[0], r[1]

    def press(self, selector: str) -> None:
        self.click(*self.middle(selector))


class Doing:
    """An act on its way: `result()` gives its answer or raises what it raised."""

    def __init__(self, act):
        self._box: dict = {}

        def run():
            try:
                self._box["got"] = act()
            except BaseException as e:  # noqa: BLE001 - raised again where it is asked for
                self._box["error"] = e
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    @property
    def over(self) -> bool:
        return not self._thread.is_alive()

    def result(self, timeout: float = 60.0):
        self._thread.join(timeout)
        assert self.over, "the act did not end"
        if "error" in self._box:
            raise self._box["error"]
        return self._box["got"]


class Stage:
    def __init__(self, proc: chromium.Chromium, render, cursor=None, guard=None):
        self.proc = proc
        self.site = chromium.Pages(render)
        # another site to Chromium, the same server
        self.other = self.site.base.replace("127.0.0.1", "localhost")
        self.panel = FakePanel(proc.devtools)
        self.urls: list[str] = []
        self.service = service.Service(
            devtools=proc.devtools, connect=FakeConnect(), opener=self._opener, panel=self.panel,
            cursor=cursor, guard=guard or leaving.Table(leaving.BUILT_IN), in_turn=lambda pid: False)
        self.runner = ServiceThread(self.service).start()
        self.people: list[Person] = []

    def _opener(self, url, devtools=None, abandon=None):
        """browser.open_url without a compositor: a new tab, in front."""
        self.urls.append(url)
        tab = browser._new_tab(devtools, url)
        devtools.activate(tab["id"])
        return tab

    # -- asking the service --

    def ask(self, op: str, timeout: float = 60.0, **args):
        return browserd.request(op, timeout, **args)

    def hand(self, op: str, **args):
        return self.ask(f"hands_{op}", hand=HAND, **args)

    def refused(self, op: str, **args) -> browserd.BrowserdError:
        with pytest.raises(browserd.BrowserdError) as e:
            self.hand(op, **args)
        assert str(e.value).endswith(".") and "!" not in str(e.value)
        return e.value

    def state(self) -> dict:
        return self.hand("watch", seen=-1, seconds=0)

    def refused_or_state(self) -> str:
        """Who holds the browser, or the code of the refusal when the hands are over."""
        try:
            return self.state()["holder"]
        except browserd.BrowserdError as e:
            return e.code

    def begin(self, still: bool = True) -> None:
        self.ask("hands_begin", hand=HAND, still=still)

    def open(self, path: str, still: bool = True, base: str = "") -> dict:
        """A new hand on a page of the test's site."""
        self.begin(still)
        got = self.hand("open", url=(base or self.site.base) + path)
        assert got["done"] is True, got
        return got

    def look(self, find: str | None = None) -> str:
        return self.hand("look", **({"find": find} if find else {}))["text"]

    def ref(self, words: str, text: str | None = None) -> str:
        """The ref of the first line of a look that holds these words."""
        text = self.look() if text is None else text
        line = next((line for line in text.splitlines() if words in line and "[e" in line), None)
        assert line is not None, f"nothing like {words!r} in:\n{text}"
        return line.split("[", 1)[1].split("]", 1)[0]

    # -- looking at the page and being the person --

    @property
    def tab(self) -> str:
        return self.runner.call(lambda: self.service.hands.hand.tab.id)

    def person(self, tab: str | None = None) -> Person:
        tab = tab or self.tab
        for p in self.people:
            if p.tab == tab:
                return p
        found = until(lambda: next((t for t in self.proc.devtools.tabs() if t["id"] == tab), None), 5,
                      "the tab")
        p = Person(found["webSocketDebuggerUrl"])
        p.tab = tab
        self.people.append(p)
        return p

    def js(self, expression: str, tab: str | None = None):
        return self.person(tab).evaluate(expression)

    def drawn(self, tab: str | None = None) -> dict | None:
        """What the overlay shows, read through DevTools because its shadow root is closed to everything in
        the page: whether the frame, the pointer, the ring and the label are seen, where they are and what the
        label says."""
        p = self.person(tab)
        root = p.call("DOM.getDocument", depth=-1, pierce=True)["root"]
        todo, host = [root], None
        while todo and host is None:
            node = todo.pop()
            host = node if node.get("localName") == handpage.TAG else None
            todo += node.get("children") or []
        if host is None:
            return None
        frame, ring, hand = host["shadowRoots"][0]["children"]
        chip = hand["children"][1]

        def of(node, js):
            handle = p.call("DOM.resolveNode", backendNodeId=node["backendNodeId"])["object"]["objectId"]
            source = ("function () { var s = getComputedStyle(this), r = this.getBoundingClientRect(); "
                      "return " + js + "; }")
            return p.call("Runtime.callFunctionOn", objectId=handle, returnByValue=True,
                          functionDeclaration=source)["result"]["value"]
        pointer = of(hand, "{x: r.left, y: r.top, seen: +s.opacity}")
        labelled = of(chip, "+s.opacity") > 0.5 and pointer["seen"]
        return {"frame": of(frame, "+s.opacity"), "pointer": pointer,
                "ring": of(ring, "{x: r.left, y: r.top, w: r.width, h: r.height, seen: +s.opacity}"),
                "label": of(chip, "this.textContent") if labelled else ""}

    def later(self, seconds: float, fn, *args) -> threading.Thread:
        def run():
            time.sleep(seconds)
            fn(*args)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    def doing(self, act, *, when: str = "", timeout: float = 10.0) -> "Doing":
        """Runs an act in a thread, and comes back once the hands have said what they are doing (`when` a
        verb)."""
        going = Doing(act)
        until(lambda: ((self.state()["doing"] or {}).get("verb") or "").startswith(when or "")
              and self.state()["doing"]
              or going.over, timeout, "the hands to begin")
        return going

    def close(self) -> None:
        self.runner.stop()
        for p in self.people:
            p.close()
        with contextlib.suppress(OSError):          # (a test may have stopped the browser)
            for tab in self.proc.devtools.tabs()[1:]:
                self.proc.devtools.close(tab["id"])
        self.site.stop()
