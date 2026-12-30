"""The browser hands without a browser: what a caller may ask, who may ask, how the state counts and is waited
for, that an act is stopped where it is, what the look at a page is written from, and the DevTools
connection's child sessions.

The hands themselves are the real ones on a real event loop, over a stand-in for the tab they are on (`Tab`).
Where a press lands, the listener and the overlay need a page: tests/test_hands_chromium.py has those. """

import asyncio
import json
import re

import pytest
from browserd_fakes.fake_cdp import FakeChrome, FakePage
from browserd_fakes.runner import FakeConnect, ServiceThread

from bombadil import browser, hypr, paths, ws
from bombadil.browserd import cdp, handpage, hands, handtab, leaving, look, service
from bombadil.browserd import client as browserd
from bombadil.connect.protocol import Refusal

HAND = "0123456789abcdef"
TOKEN = "xox" + "p-" + "-".join(["1" * 12, "2" * 12, "a" * 24])     # a token-shaped value, made here


# -- the hands over a stand-in for a tab --

# What is on the stand-in's page: the number of the element -> what the guard is told of it.
THINGS = {1: {"name": "Generate token", "role": "button", "tag": "button"},
          2: {"name": "Send", "role": "button", "tag": "button"}}


class Tab:
    """The tab the hands are on, as far as they ask it anything. It keeps what was done to the page, in
    order."""

    slow = 0.0          # how long a glide takes
    closing = 0.0       # and taking everything off the page

    @classmethod
    async def open(cls, tab_id, address, own, mark, still, tell):
        tab = cls()
        tab.id, tab.own, tab.mark, tab.still, tab.tell = tab_id, own, mark, still, tell
        tab.main, tab.url, tab.title, tab.loader = "main", "https://acme.example/", "Acme", "L1"
        tab.gone = tab.held = tab.moved = tab.failed = tab.touched = tab.loading = False
        tab.dialog = tab.nav = None
        tab.did, tab.flying, tab.opened, tab.requests, tab.downloads = [], {}, [], 0, 0
        tab.hidden, tab.changed = False, 1
        cls.last = tab
        return tab

    def begin(self):
        self.moved = False

    async def page(self):
        await asyncio.sleep(0)
        return {"url": self.url, "title": self.title, "hidden": self.hidden, "ready": "complete", "h": 800}

    async def run(self, name, args=None, *a, **kw):
        self.did.append(name)
        if name == "glide":
            await asyncio.sleep(self.slow)

    async def on(self, handle, name, *a, **kw):
        self.did.append(name)
        return "state" if name == "state" else True

    async def locate(self, el, scroll=True):
        return handtab.Spot(el, 50, 50, {"x": 0, "y": 0, "w": 9, "h": 9}, "o1", "o1")

    async def look_round(self, spot):
        spot.control, spot.about = "o1", dict(THINGS[spot.el.backend])

    async def outermost(self, el):
        return "o1"

    async def press(self, spot):
        self.did.append("press")
        return True

    async def settled(self, *a, **kw):
        await asyncio.sleep(0)
        return "settled", self.changed

    async def navigate(self, url):
        self.url, self.moved = url, True
        return {}

    async def hush(self):
        self.did.append("hush")

    async def nothing(self, *a, **kw):
        pass
    choosers = watch = forget = hover = aim = nothing

    async def close(self):
        await asyncio.sleep(self.closing)
        self.did.append("close")


class Panel:
    def __init__(self):
        self.on_screen, self.hypr = True, hypr.Hyprland()

    def shown(self):
        return self.on_screen


@pytest.fixture
def desk(home, monkeypatch):
    """`desk(test, **kw)`: runs `test(hands)` on a loop, with hands on the stand-in's page."""
    monkeypatch.setattr(hands, "HandTab", Tab)
    monkeypatch.setattr(Tab, "slow", 0.0)
    monkeypatch.setattr(Tab, "closing", 0.0)
    logged = []

    def run(test, still=True, **kw):
        async def go():
            async def open_tab(url, abandon):
                return {"id": "T1", "url": url, "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/page/T1"}

            async def tabs():
                return [await open_tab("https://acme.example/", None)]
            kw.setdefault("guard", leaving.Table(leaving.BUILT_IN))
            kw.setdefault("cursor", lambda: None)
            h = hands.Hands(open_tab, tabs, panel=Panel(), log=logged.append, **kw)
            try:
                await ask(h, "begin", still=still)
                await ask(h, "open", url="https://acme.example/")
                for i in (1, 2):
                    assert h.hand.refs.name(handtab.El(None, "main", i)) == f"e{i}"
                return await asyncio.wait_for(test(h), 20)
            finally:
                await h.close()
        got = asyncio.run(go())
        assert not any("Acme" in line or "Send" in line for line in logged)     # a log has no word of a page
        return got
    return run


async def ask(h, op, **args):
    return await h.op(f"hands_{op}")({"hand": HAND, **args})


async def refusal(coro) -> Refusal:
    with pytest.raises(Refusal) as e:
        await coro
    return e.value


def heard(h, **message):
    h.hand.told(h.hand.tab, "heard", message)


def test_doing_is_said_before_the_pointer_moves_and_is_over_with_the_act(desk):
    async def test(h):
        Tab.slow = 0.3
        seen = h.hand.seq
        act = asyncio.ensure_future(ask(h, "click", ref="e1"))
        state = await ask(h, "watch", seen=seen, timeout=5)
        assert state["doing"] == {"verb": "click", "name": "Generate token", "host": "acme.example"}
        assert state["seq"] == seen + 1 and state["holder"] == "machine" and state["untrusted"] is True
        assert "press" not in Tab.last.did
        got = await act
        assert got["done"] is True and got["stop"] is None and "press" in Tab.last.did
        assert (await ask(h, "watch", seen=state["seq"], timeout=5))["doing"] is None
    desk(test)


def test_a_watch_answers_at_its_time_when_nothing_changes(desk):
    async def test(h):
        loop = asyncio.get_running_loop()
        began, seen = loop.time(), h.hand.seq
        state = await ask(h, "watch", seen=seen, timeout=0.2)
        assert state["seq"] == seen and 0.15 < loop.time() - began < 2
        waiting = asyncio.ensure_future(ask(h, "watch", seen=seen, timeout=30))
        await asyncio.sleep(0.05)
        await ask(h, "end")
        assert (await waiting)["holder"] == "nobody"        # the end wakes who waits
        assert (await refusal(ask(h, "watch", seen=0, timeout=0))).code == "no_hand"
    desk(test)


def test_a_press_that_reaches_people_is_never_made(desk):
    async def test(h):
        got = await ask(h, "click", ref="e2")
        assert (got["done"], got["stop"]) == (False, {"why": "leaving", "button": "Send"})
        assert "press" not in Tab.last.did and "wait" in Tab.last.did and "want" in Tab.last.did
        state = h.hand.state()
        assert (state["holder"], state["wants"]) == ("machine", "Send")
        heard(h, k="press", what="Send")
        assert (h.hand.holder, h.hand.why) == ("person", "took")
        heard(h, k="wanted")
        state = h.hand.state()
        assert (state["why"], state["wants"]) == ("pressed", None)
        assert state["did"] == [{"kind": "click", "name": "Send"}]
    desk(test)


def test_no_press_starts_the_way_to_a_setups_pages_and_one_elsewhere_ends_it(desk):
    # A link in a message can lead to a service's settings page with a stranger's app filled in, so the way there is
    # the machine's own only when connect_start opened it (docs/design/setting-up.md, rule 4).
    settings, consent = "https://api.slack.com/apps?new_app=1", "https://acme.slack.com/oauth/v2/authorize"

    async def test(h):
        def press(url):
            h.hand.tab.url = url
            h.hand._pressing_on()
            return h.hand.from_setup
        await ask(h, "setup", setup=["slack"])
        assert not press(settings), "reached by a link"
        await ask(h, "open", url=settings, trusted=True)
        assert press(settings) and press(consent) and press(settings)
        assert not press("https://mail.example.com/inbox")
        assert not press(settings), "a press on the way back does not start it again"
        await ask(h, "open", url=settings)
        assert not press(settings), "opened by the model"
    desk(test, guard=leaving.load(paths.leaving_table()))


def test_a_takeover_stops_an_act_where_it_is_and_the_ones_that_wait(desk):
    async def test(h):
        Tab.slow = 5
        act = asyncio.ensure_future(ask(h, "click", ref="e1"))
        behind = asyncio.ensure_future(ask(h, "click", ref="e1"))
        await asyncio.sleep(0.1)
        began = asyncio.get_running_loop().time()
        heard(h, k="key")
        for task in (act, behind):
            e = await refusal(task)
            assert (e.code, str(e)) == ("taken", "The person has the browser.")
        assert asyncio.get_running_loop().time() - began < 1
        await asyncio.sleep(0.05)
        assert "press" not in Tab.last.did and "hush" in Tab.last.did
        assert (await refusal(ask(h, "look"))).code == "taken"
        assert (await refusal(ask(h, "over", why="asked"))).code == "taken"
    desk(test)


def test_the_end_stops_an_act_too(desk):
    async def test(h):
        Tab.slow = 5
        act = asyncio.ensure_future(ask(h, "click", ref="e1"))
        await asyncio.sleep(0.1)
        assert await ask(h, "end") == {}
        assert (await refusal(act)).code == "no_hand"
        assert "press" not in Tab.last.did and Tab.last.did[-1] == "close"
        assert await ask(h, "end") == {}
    desk(test)


def test_an_end_that_takes_its_time_does_not_end_the_hands_after_it(desk):
    async def test(h):
        Tab.closing = 0.3
        old, tab = h.hand, Tab.last
        ending = asyncio.ensure_future(ask(h, "end"))
        await asyncio.sleep(0.05)
        await h.op("hands_begin")({"hand": "f" * 16})
        assert old.ended and "close" in tab.did         # the new ones begin once the page is clean
        await ending
        assert h.hand is not None and h.hand.name == "f" * 16 and not h.hand.ended
    desk(test)


def test_two_acts_are_done_one_after_the_other(desk):
    async def test(h):
        Tab.slow = 0.1
        await asyncio.gather(ask(h, "click", ref="e1"), ask(h, "click", ref="e1"))
        did = [d for d in Tab.last.did if d in ("glide", "press")]
        assert did == ["glide", "press", "glide", "press"]
    desk(test)


def test_a_page_that_never_answers_is_given_up(desk, monkeypatch):
    monkeypatch.setattr(hands, "ACT_S", 0.4)

    async def test(h):
        Tab.slow = 60
        e = await refusal(ask(h, "click", ref="e1"))
        assert (e.code, str(e)) == ("page", "The page did not answer.")
        assert h.hand.holder == "machine" and h.hand.doing is None
    desk(test)


def test_a_mouse_that_moved_is_asked_about_once_and_only_when_the_page_saw_one(desk, monkeypatch):
    monkeypatch.setattr(hands, "GRACE_S", 0.0)
    at, asked = [500, 500], []

    def cursor():
        asked.append(1)
        return tuple(at)

    async def test(h):
        await asyncio.sleep(0.1)
        del asked[:]
        await asyncio.sleep(0.3)
        assert asked == []                          # nothing polls
        for i in range(30):
            heard(h, k="move", x=i, y=i)
        await asyncio.sleep(0.2)
        assert 1 <= len(asked) <= 3 and h.hand.holder == "machine"      # the page moved under it
        at[0] += 7
        heard(h, k="move", x=1, y=1)
        await asyncio.sleep(0.1)
        assert h.hand.holder == "machine"
        at[0] += 1
        heard(h, k="move", x=2, y=2)
        await asyncio.sleep(0.1)
        assert (h.hand.holder, h.hand.why) == ("person", "took")
    desk(test, cursor=cursor)


def test_without_a_compositor_the_pages_own_numbers_have_to_do(desk, monkeypatch):
    monkeypatch.setattr(hands, "GRACE_S", 0.0)

    async def test(h):
        heard(h, k="move", x=10, y=10)
        heard(h, k="move", x=17, y=10)
        heard(h, k="move", x="12", y=None)          # not numbers: nothing was said
        assert h.hand.holder == "machine"
        heard(h, k="move", x=18, y=10)
        assert h.hand.holder == "person"
    desk(test)


def test_moves_and_the_end_of_a_flick_do_not_count_when_the_panel_has_just_come(desk, monkeypatch):
    monkeypatch.setattr(hands, "GRACE_S", 5.0)
    monkeypatch.setattr(hands, "WHEEL_GRACE_S", 0.2)

    async def test(h):
        h.hand._panel_moved()
        heard(h, k="move", x=10, y=10)
        heard(h, k="move", x=300, y=10)
        heard(h, k="wheel")
        assert h.hand.holder == "machine"
        await asyncio.sleep(0.25)
        heard(h, k="wheel")
        assert h.hand.holder == "person"
        await ask(h, "begin")
        await ask(h, "open", url="https://acme.example/")
        heard(h, k="press", what="")                # a press counts from the first moment
        assert h.hand.holder == "person" and h.hand.did == []
    desk(test)


def test_what_they_did_is_cut_cleaned_and_kept_without_what_an_address_carries(desk):
    async def test(h):
        await ask(h, "over", why="signin")
        heard(h, k="press", what="x" * 500)
        heard(h, k="press", what=f"Copy {TOKEN} \u202e\n now")
        heard(h, k="key")
        heard(h, k="wheel")
        heard(h, k="nonsense")
        first, second = h.hand.state()["did"]
        assert len(first["name"]) <= 80 and TOKEN not in second["name"] and "\n" not in second["name"]
        h.hand.tab.url = f"https://alex:pw@acme.example:8443/a/{TOKEN}?q=typed#there"
        for _ in range(2):          # the same page twice is once
            h.hand.told(h.hand.tab, "navigated", {"asked": False, "within": False})
        did = h.hand.state()["did"]
        assert len(did) == 3 and did[2]["kind"] == "page"
        assert did[2]["url"].startswith("https://acme.example:8443/a/")
        assert not any(w in str(did) for w in ("typed", "there", TOKEN, "alex", "pw"))
    desk(test, clean=service.hide_tokens)


def test_hands_nobody_asks_about_end_and_an_act_on_its_way_keeps_them(desk, monkeypatch):
    monkeypatch.setattr(hands, "LEASE_S", 0.3)

    async def test(h):
        Tab.slow = 0.8
        assert (await ask(h, "click", ref="e1"))["done"] is True
        await asyncio.sleep(0.8)
        assert h.hand.ended and "close" in Tab.last.did
        assert (await refusal(ask(h, "look"))).code == "no_hand"
    desk(test)


def test_an_address_is_opened_in_a_tab_of_the_hands_own_and_the_next_in_the_same(desk):
    async def test(h):
        first = Tab.last
        got = await ask(h, "open", url="https://acme.example/two")
        assert Tab.last is first and got["page"]["url"] == "https://acme.example/two" and got["own"] is True
        assert got["happened"] == ["navigated"]
    desk(test)


def test_a_panel_nobody_can_say_anything_about_is_fine_and_one_put_away_is_not(desk):
    async def test(h):
        h.panel.on_screen = None
        assert (await ask(h, "click", ref="e1"))["done"] is True
        h.panel.on_screen = False
        e = await refusal(ask(h, "click", ref="e1"))
        assert e.code == "hidden" and h.hand.why == "hidden"
    desk(test)


def test_a_key_with_nothing_under_it_is_judged_all_the_same(desk):
    """A page that draws itself, like a sheet, takes the keys though nothing on it has the keyboard."""
    asked = []

    class Guard:
        def enter(self, target):
            asked.append((target.tag, target.top_host, target.name))
            return leaving.Stop("shared")

    async def test(h):
        async def active():
            return None
        Tab.last.active = active
        got = await ask(h, "key", key="Delete")
        assert got["stop"] == {"why": "shared", "button": ""} and h.hand.why == "shared"
        assert asked == [("body", "acme.example", "")]
    desk(test, guard=Guard())


def test_the_seven_words_of_a_target_come_from_the_page_and_what_was_typed_from_the_hands(desk):
    got = []

    class Guard:
        def click(self, target):
            got.append(target)

    async def test(h):
        h.hand.typed = True
        await ask(h, "click", ref="e1")
        # before the glide, after it, and with nothing between it and the press
        assert len(got) == 3
        assert got[0].top_host == "acme.example" and got[0].path == "/" and got[0].typed is True
        assert got[0].name == "Generate token" and got[0].role == "button"
    desk(test, guard=Guard())


def test_a_broken_table_is_said_in_the_log_once_and_holds_every_button_back(home, monkeypatch, tmp_path):
    table = tmp_path / "leaving.toml"
    table.write_text("[nonsense\n")
    monkeypatch.setattr(hands, "HandTab", Tab)
    monkeypatch.setattr(hands.leaving, "load", lambda load=leaving.load: load(table))
    logged = []

    async def test():
        async def open_tab(url, abandon):
            return {"id": "T1", "url": url, "webSocketDebuggerUrl": "ws://127.0.0.1:1/devtools/page/T1"}

        async def tabs():
            return []
        h = hands.Hands(open_tab, tabs, panel=Panel(), cursor=lambda: None, log=logged.append)
        for _ in range(3):
            await ask(h, "begin", still=True)
        await ask(h, "open", url="https://acme.example/")
        h.hand.refs.name(handtab.El(None, "main", 1))
        got = await ask(h, "click", ref="e1")           # "Generate token", which the whole table lets through
        assert got["done"] is False and got["stop"]["why"] == "unreadable"
        await h.close()
    asyncio.run(test())
    assert len(logged) == 1 and logged[0].startswith("the guard: leaving.toml")


# -- what a caller may ask, over the socket --

@pytest.fixture
def served(home):
    chrome = FakeChrome().start()
    inside = []
    svc = service.Service(devtools=browser.DevTools(port=chrome.port), connect=FakeConnect(),
                          in_turn=lambda pid: bool(inside))
    runner = ServiceThread(svc).start()
    svc.chrome, svc.inside = chrome, inside
    yield svc
    runner.stop()
    chrome.stop()


def code(op, **args) -> tuple[str, str]:
    with pytest.raises(browserd.BrowserdError) as e:
        browserd.request(op, 5, **args)
    assert str(e.value).endswith(".") and "!" not in str(e.value)
    return e.value.code, str(e.value)


def test_nothing_inside_a_turn_may_move_the_hands(served):
    assert set(hands.ARGS) <= set(service.OPS) and len(hands.ARGS) == 12
    served.inside.append(True)
    for op, args in hands.ARGS.items():
        assert code(op, **{a: "x" for a in args if a != "timeout"})[0] == "refused", op
    assert served.hands.hand is None and served.chrome.commands == []


def test_a_request_that_is_not_right_is_said_in_a_sentence(served):
    for bad in (None, "", "ABCDEF0123", "short", "g" * 16, "a" * 65, 7):
        assert code("hands_begin", hand=bad)[0] == "bad_request"
    assert code("hands_begin", hand=HAND, still="yes") == ("bad_request", "still is true or false.")
    assert code("hands_begin", hand=HAND, quick=True)[0] == "bad_request"
    assert code("hands_look", hand=HAND) == ("no_hand", "Those hands are not on the browser any more.")
    assert browserd.request("hands_begin", hand=HAND) == {"hand": HAND}
    assert code("hands_look", hand="f" * 16)[0] == "no_hand"
    for url in (None, "", "example.com", "file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi",
                "https://", "https://exa mple.com/", "https://example.com/\n", "chrome://settings",
                "https://e.com/" + "a" * 8000, "http://[::1"):
        refused = ("bad_request", "That is not a web address I can open.")
        assert code("hands_open", hand=HAND, url=url) == refused, url
    for ref in (None, "12", "e0", "e", "E5", "e1;drop", "e" + "1" * 20, 4):
        assert code("hands_click", hand=HAND, ref=ref)[0] == "bad_request"
        assert code("hands_type", hand=HAND, ref=ref, text="x")[0] == "bad_request"
    for text in (None, 5, "x" * 20_001):
        assert code("hands_type", hand=HAND, ref="e1", text=text)[0] == "bad_request"
    assert code("hands_type", hand=HAND, ref="e1", text="x", enter=1)[0] == "bad_request"
    for key in (None, "a", "Ctrl+W", "F12", "enter", ["Enter"]):
        assert code("hands_key", hand=HAND, key=key)[0] == "bad_request"
    for to in (None, "left", 3, ["down"]):
        assert code("hands_scroll", hand=HAND, to=to)[0] == "bad_request"
    for start in (-1, "0", 1.5, True):
        assert code("hands_read", hand=HAND, start=start)[0] == "bad_request"
    for find in ("", "  ", 5, "x" * 201):
        assert code("hands_look", hand=HAND, find=find)[0] == "bad_request"
    for why in (None, "leaving", "took", "hidden", ["asked"]):
        assert code("hands_over", hand=HAND, why=why)[0] == "bad_request"
    for args in ({}, {"seen": "1", "seconds": 1}, {"seen": True, "seconds": 1}, {"seen": 1},
                 {"seen": 1, "seconds": 31}, {"seen": 1, "seconds": -1}):
        assert code("hands_watch", hand=HAND, **args)[0] == "bad_request"
    assert code("hands_end")[0] == "bad_request"
    assert served.chrome.commands == [] and served.chrome.opened == []


def test_every_key_the_contract_names_is_there():
    assert list(hands.KEYS) == ["Enter", "Tab", "Shift+Tab", "Escape", "Space", "ArrowUp", "ArrowDown",
                                "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End", "Backspace",
                                "Delete"]


def test_beginning_and_the_state_touch_no_page(served):
    served.chrome.add_tab(FakePage("https://acme.example/", "Acme"))
    browserd.request("hands_begin", hand=HAND)
    state = browserd.request("hands_watch", hand=HAND, seen=-1, seconds=0)
    assert state == {"seq": 1, "holder": "machine", "why": None, "doing": None, "wants": None, "page": None,
                     "did": [], "untrusted": True}
    for op, args in (("click", {"ref": "e1"}), ("type", {"ref": "e1", "text": "x"})):
        assert code(f"hands_{op}", hand=HAND, **args)[0] == "stale"
    for op, args in (("key", {"key": "Enter"}), ("scroll", {"to": "down"}), ("read", {})):
        assert code(f"hands_{op}", hand=HAND, **args) == ("no_tab", "There is no page open.")
    assert served.chrome.commands == []
    assert browserd.request("hands_end", hand=HAND) == {} == browserd.request("hands_end", hand=HAND)


def test_a_look_with_no_page_open_says_so(served):
    browserd.request("hands_begin", hand=HAND)
    assert code("hands_look", hand=HAND) == ("no_tab", "There is no page open.")


def test_the_reading_half_never_opens_the_page_for_the_hands(served):
    tab = browserd.request("open", url="https://api.slack.test/apps")["tab"]
    browserd.request("hands_begin", hand=HAND)
    kind, words = code("hands_look", hand=HAND)
    assert kind == "refused" and words == "Something is being connected in that page, so the hands stay off it."
    assert served.current == tab["id"]


# -- the scripts --

def test_a_callers_words_reach_a_page_as_data_and_nothing_else():
    nasty = "'); alert(1); (\u2028</script>\"\\"
    text = handpage.expression("glide", {"label": nasty})
    head, data = text.rsplit("\n(", 1)
    assert head == "/*bombadil-hands:glide*/\n" + handpage.CALLS["glide"]
    assert json.loads(data[:-1]) == {"label": nasty} and data.isascii()
    with pytest.raises(KeyError):
        handpage.expression("anything else")
    with pytest.raises(ValueError):
        handpage.install(float("nan"), False)


def test_the_listener_never_says_which_key_nor_what_a_box_holds():
    source = handpage.INSTALL
    said = re.findall(r"say\(\{(.*?)\}\)", source)
    assert len(said) >= 7
    assert not any("e.key" in s or "value" in s or "innerText" in s for s in said)
    # nothing is stopped but what is left of a press of the machine's own that went astray
    own = [re.search(r"\n  function " + name + r"\(e\) \{.*?\n  \}", source, re.DOTALL).group()
           for name in ("meets", "rest")]
    assert "if (ours(e)) {" in source and source.count("meets(e)") == 2
    assert "performance.now() > until" in own[1]
    for word in ("preventDefault", "stopPropagation", "stopImmediate"):
        assert word not in source.replace(own[0], "").replace(own[1], "")
    assert "setInterval" not in source and "requestAnimationFrame" not in source and "infinite" not in source


def test_the_mark_is_exact_in_the_bits_an_event_has():
    import struct
    h = hands.Hands(None, None)

    async def marks():
        out = []
        for _ in range(50):
            hand = hands.Hand(HAND, True, h, None)
            out.append(hand.mark)
            await hand.end()
        return out
    for mark in asyncio.run(marks()):
        assert struct.unpack("f", struct.pack("f", mark))[0] == mark and 0 < mark < 0.02


# -- small things --

@pytest.mark.parametrize("url, want", [
    ("https://acme.example/a/b?q=1#x", "https://acme.example/a/b"),
    ("http://acme.example", "http://acme.example"),
    ("https://alex:pw@acme.example:8443/", "https://acme.example:8443/"),
    ("http://[::1]:80/x?y", "http://[::1]:80/x"),
    ("chrome://settings/", ""), ("about:blank", ""), ("data:text/html,hi", ""), ("http://[::1", ""),
    ("", "")])
def test_an_address_is_told_without_what_it_carries(url, want):
    assert hands.bare(url) == want


def test_where_the_mouse_is_comes_from_the_compositor_or_from_nobody():
    class Hypr:
        available = True
        said = '{"x": 12, "y": 340}'

        def request(self, what, timeout=0):
            assert what == "j/cursorpos"
            if isinstance(self.said, Exception):
                raise self.said
            return self.said
    hyprland = Hypr()
    assert hands.cursor(hyprland) == (12, 340)
    for wrong in ("", "unknown request", "[]", '{"x": 1}', OSError("gone"), RuntimeError("no")):
        hyprland.said = wrong
        assert hands.cursor(hyprland) is None
    hyprland.available = False
    assert hands.cursor(hyprland) is None


# -- writing down a look --

def node(i, role, name="", kids=(), backend=None, ignored=False, value=None, **props):
    out = {"nodeId": str(i), "role": {"value": role}, "name": {"value": name},
           "childIds": [str(k) for k in kids], "backendDOMNodeId": backend or i, "ignored": ignored,
           "properties": [{"name": k, "value": {"value": v}} for k, v in props.items()]}
    if value is not None:
        out["value"] = {"value": value}
    return out


def written(nodes, **frame) -> tuple[str, look.Refs]:
    refs = look.Refs()
    at = look.Look(None, refs)
    at._write(look._Frame(None, "main", nodes, **frame), 0, None, 0.0)
    return look.write(at.lines, 800), refs


def test_a_look_is_written_from_what_a_screen_reader_is_told():
    text, refs = written([
        node(1, "RootWebArea", "Shop", [2, 3, 5, 7, 9, 12]),
        node(2, "heading", "Basket", level=2),
        node(3, "LabelText", "", [4]), node(4, "StaticText", "Coupon"),
        node(5, "textbox", "Coupon", [6], value="SAVE", focused=True, required=True),
        node(6, "StaticText", "SAVE"),
        node(7, "paragraph", "", [8]), node(8, "StaticText", "Two \u202ethings\n here"),
        node(9, "dialog", "", [10, 11]), node(10, "button", "Close"), node(11, "button", "Go", disabled=True),
        node(12, "generic", "", [13], ignored=True), node(13, "link", "Help", [14]),
        node(14, "StaticText", "Help")])
    assert text.splitlines() == [
        'heading 2 "Basket"', "[e1] textbox \"Coupon\" holding 'SAVE' (required, focused)",
        '"Two things here"', "dialog",
        '  [e2] button "Close"', '  [e3] button "Go" (disabled)', '[e4] link "Help"']
    assert refs.get("e2").backend == 10 and refs.get("e9") is None


def test_a_box_that_was_a_password_is_never_read_out():
    text, _ = written([node(1, "RootWebArea", "", [2, 3]), node(2, "textbox", "Password", value="hunter22"),
                       node(3, "textbox", "Code")], secret={2, 3})
    assert text.splitlines() == ['[e1] textbox "Password" (filled in, not shown)',
                                 '[e2] textbox "Code" (empty)']


def test_a_box_a_script_listens_on_is_named_and_one_round_other_controls_is_not():
    nodes = [node(1, "RootWebArea", "", [2, 5]),
             node(2, "generic", "", [3, 4], ignored=True), node(3, "button", "Inside"),
             node(4, "StaticText", "words"), node(5, "generic", "", [6], ignored=True),
             node(6, "StaticText", "Bare")]
    places = {i: (10.0 * i, 20.0) for i in range(1, 7)}
    text, _ = written(nodes, clickable={2, 5}, at=places)
    assert text.splitlines() == ['[e1] button "Inside"', '"words"', '[e2] clickable "Bare"']


def test_a_long_look_keeps_what_is_nearest_to_what_is_seen():
    lines = [look.Line(0, f'[e{i}] button "Number {i}"', y=i * 100.0) for i in range(1000)]
    text = look.write(lines, 800, limit=1000)
    assert len(text) < 1200 and '"Number 0"' in text and '"Number 999"' not in text
    assert "more left out" in text
    assert text.endswith("(This page is long. Scroll and look again, or look with the words you want.)")
    for line in lines:
        line.y -= 50_000
    text = look.write(lines, 800, limit=1000)
    assert '"Number 500"' in text and '"Number 0"' not in text and text.startswith("... ")


def test_looking_for_words_gives_what_has_them_and_what_that_is_in():
    dialog = look.Line(0, 'dialog "Delete the project"', 0)
    lines = [look.Line(0, 'heading "Projects"', 0), dialog, look.Line(1, '[e1] button "Cancel"', 0, dialog),
             look.Line(1, '[e2] button "Delete it"', 0, dialog), look.Line(0, '[e3] link "Help"', 0)]
    assert [ln.text for ln in look.find(lines, "delete IT")] == [dialog.text, '[e2] button "Delete it"']
    # none has both: any will do
    assert [ln.text for ln in look.find(lines, "help me")] == ['[e3] link "Help"']
    assert look.find(lines, "zebra") == [] == look.find(lines, " ... ")


def test_a_name_is_never_given_twice():
    refs = look.Refs()
    one, two = handtab.El(None, "main", 7), handtab.El(None, "inner", 7)
    assert (refs.name(one), refs.name(two), refs.name(one)) == ("e1", "e2", "e1")
    refs.drop("inner")
    assert refs.get("e2") is None and refs.get("e1") == one and refs.name(two) == "e3"
    refs.secret.add((None, "main", 7))
    refs.drop(None)
    assert refs.get("e1") is None and refs.name(one) == "e4" and refs.secret == set()


# -- the connection's child sessions --

def test_a_childs_events_never_pass_for_the_pages_own():
    async def go():
        got, sent = [], []

        async def serve(reader, writer):
            sock = await ws.accept(reader, writer)
            try:
                while True:
                    msg = json.loads(await sock.recv())
                    sent.append((msg["method"], msg.get("sessionId")))
                    if msg["method"] == "Fail":
                        error = {"code": -32000, "message": msg["params"]["m"]}
                        await sock.send(json.dumps({"id": msg["id"], "error": error}))
                        continue
                    await sock.send(json.dumps({"method": "Page.frameNavigated", "params": {"n": 1},
                                                "sessionId": "S1"}))
                    await sock.send(json.dumps({"method": "Page.frameNavigated", "params": {"n": 2}}))
                    await sock.send(json.dumps({"id": msg["id"], "result": {"value": msg.get("sessionId")}}))
            except ws.WebSocketError:
                pass
        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        port, closed = server.sockets[0].getsockname()[1], []
        address = f"ws://127.0.0.1:{port}/devtools/page/T"
        plain = await cdp.Session.open("T", address, lambda s, m, p: got.append(("page", p["n"])))
        # a caller that asked for no child sessions hears nothing of them
        assert got == [("page", 2)]
        await plain.close()
        s = await cdp.Session.open("T", address, lambda s, m, p: got.append(("page", p["n"])),
                                   on_child=lambda s, sid, m, p: got.append((sid, p["n"])),
                                   on_closed=closed.append)
        assert got[1:] == [("S1", 1), ("page", 2)]
        assert await s.call("Hello", sid="S1") == {"value": "S1"} and sent[-1] == ("Hello", "S1")
        answers = s.burst([("One", {}), ("Two", {}), ("Three", {})], "S1")
        assert [cdp.Session._result(await a)["value"] for a in answers] == ["S1"] * 3
        assert [m for m, _ in sent[-3:]] == ["One", "Two", "Three"]
        for words, what, transient in (("Node is detached from document", cdp.DETACHED, False),
                                       ("No node with given id found", cdp.NO_NODE, False),
                                       ("Could not compute box model.", cdp.NO_BOX, False),
                                       ("Cannot find context with specified id", cdp.NO_CONTEXT, True),
                                       ("Session with given id not found.", cdp.NO_SESSION, False),
                                       ("Else", "", False)):
            with pytest.raises(cdp.Failed) as e:
                await s.call("Fail", {"m": words})
            assert (e.value.what, e.value.transient) == (what, transient) and words not in str(e.value)
        server.close()
        for task in asyncio.all_tasks() - {asyncio.current_task(), s._reader}:
            task.cancel()
        await s.sock.close()
        await asyncio.wait_for(asyncio.shield(s._reader), 5)
        assert closed == [s] and s.closed
        with pytest.raises(cdp.Gone):
            s.burst([("One", {})])
        await s.close()
    asyncio.run(go())


def test_an_address_of_another_computer_is_not_a_tab_of_ours():
    for address, good in (("ws://127.0.0.1:9222/devtools/page/T", True), ("ws://localhost:9222/x", True),
                          ("ws://10.0.0.7:9222/x", False), ("ws://127.0.0.1.example.com/x", False),
                          (None, False), ("ws://[::1", False)):
        assert (cdp.local_address({"webSocketDebuggerUrl": address}) is not None) is good
