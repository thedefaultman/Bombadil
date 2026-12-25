"""Who has the browser: that the person's hand on the page stops everything of the machine's, however slow the
compositor is to say where the mouse is, that a stopped act says what it had already done, where the page went and
who sent it there, and what becomes of a button that waited.

As in test_hands_chromium.py the hands work in a real headless Chromium and the person is a second DevTools
connection to the same tab. What the compositor says of the mouse is the test's own (`Mouse`): quick, late or silent.
Skips when there is no Chromium; what needs none is at the end.
"""

import asyncio
import itertools
import random
import threading
import time

import pytest
from browserd_fakes import chromium
from browserd_fakes.fake_cdp import FakeChrome
from browserd_fakes.hands_stage import HAND, HOSTS, Stage
from browserd_fakes.runner import FakeConnect, ServiceThread
from browserd_fakes.stage import until

from bombadil import browser
from bombadil.browserd import cdp, handpage, hands, handtab, leaving, service
from bombadil.browserd import client as browserd

STOPPER = """<script>[%s].forEach(function (t) {
  addEventListener(t, function (e) { e.stopImmediatePropagation(); }, true); });</script>"""

PAGES = {
    "/": """<title>Shop</title><body style="margin:20px"><h1>Things</h1>
<button id=b style="width:160px;height:40px" onclick="out.textContent = ++n + ' in the basket'">Add to basket</button>
<p id=out></p><label>Name <input id=name></label> <textarea id=area aria-label=Notes></textarea>
<div style="height:1500px"></div><script>var n = 0;</script>""",
    # the press is answered by a server that takes its time
    "/slow": """<title>Shop</title><button onclick="out.textContent = ++n; fetch('/wait')">Add to basket</button>
<p id=out></p><input id=box aria-label="Your name" oninput="if (!window.f) f = fetch('/wait')">
<form action="/wait"><input id=q type=search aria-label="Find it"><button>Search</button></form>
<script>var n = 0;</script>""",
    "/one": """<title>One</title><h1>One</h1><button>Quiet</button><a href="/two">On to two</a>
<button onclick="history.back()">Go back</button> <button onclick="history.pushState({}, '', '/one?more')">More</button>
<iframe title="Other site" src="{other}/inside" style="width:300px;height:60px"></iframe>""",
    "/inside": """<a href="/two" target=_top>Out of here</a> <a href="/two" target=_top rel=noreferrer>Out unseen</a>""",
    # pages that go back by themselves long after anybody touched them, as one does when a slow save is done
    "/late": """<title>Late</title><button onclick="setTimeout(function () { history.back(); }, 1500)">Save</button>
<button onclick="history.pushState({}, '', '/late?in'); setTimeout(function () { history.back(); }, 1500)">Shut</button>""",
    # a page that has the next one drawn ahead of time
    "/ahead": """<title>Ahead</title><a href="/drawn">On to the next</a><script type=speculationrules>
{"prerender": [{"source": "list", "urls": ["/drawn"], "eagerness": "immediate"}]}</script>""",
    "/drawn": "<title>Drawn</title><button onclick=\"document.title = 'PRESSED'\">Show all</button>",
    "/two": "<title>Two</title><h1>Two</h1><button onclick=\"document.title = 'PRESSED'\">Show all</button>",
    # a letter that can be sent with a key, thrown away, put out of sight or drawn anew
    "/letter": """<title>Letter</title><div id=place></div><script>
function draw(label) { place.innerHTML = '<div id=letter><textarea aria-label=Message></textarea><button id=send ' +
  'aria-label="' + (label || 'Send') + '">Send</button><button id=away>Discard</button></div>';
  send.onclick = function () { document.title = 'SENT'; };
  away.onclick = function () { letter.remove(); }; }
draw();
addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.ctrlKey) { letter.remove(); document.title = 'SENT'; } });
</script>""",
    "/framed": """<title>Framed</title><iframe id=f src="{other}/letter" style="width:500px;height:200px"></iframe>""",
    "/deep": """<title>Deep</title><iframe id=f src="{other}/within" style="width:600px;height:300px"></iframe>""",
    "/within": """<iframe src="/letter" style="width:500px;height:200px"></iframe>
<script>onmessage = function () { location = '/two'; };</script>""",
    "/pops": """<title>Pops</title><style>[data-shut] #sheet { display: none }</style><div id=pop popover>
<textarea aria-label=Message></textarea><button id=send>Send</button></div><div id=sheet><button>Post</button></div>""",
    "/hears": "<title>Hears</title>" + STOPPER % "'pointerdown','keydown','pointermove','wheel','mousedown'"
              + "<button onclick=\"document.title = 'pressed'\">Hello</button><input id=i aria-label=Box>",
    "/deaf": "<title>Deaf</title>" + STOPPER % "'pointerdown','pointermove','pointerrawupdate','pointerup','mousemove'"
             + "<button onclick=\"document.title = 'pressed'\">Hello</button><input id=i aria-label=Box>",
    "/busy": """<title>Busy</title><button>Quiet</button><script>function hang(ms) { setTimeout(function () {
var t = performance.now(); while (performance.now() - t < ms); }, 20); }</script>""",
    # a page that moves the keyboard by itself: a dialog that opens has it on its first button
    "/order": """<title>Order</title><form role=search onsubmit="document.title = 'SEARCHED'; return false">
<input id=q type=search aria-label="Find it" oninput="if (location.search) setTimeout(ask, 400)"><button>Search</button>
</form><textarea id=area aria-label=Notes>abc</textarea><ul id=days tabindex=0><li>Dentist</li></ul>
<dialog id=d><button autofocus onclick="document.title = 'PAID'">Pay now</button></dialog>
<script>function ask() { d.showModal(); }
days.onkeydown = function (e) { if (e.key === 'Backspace') document.title = 'DELETED'; };</script>""",
    # one that puts something else under the pointer as the press comes down, once or for ever
    "/slips": """<title>Slips</title><body style="margin:0"><style>button { display:block; width:300px;
height:60px }</style><div id=over></div><button onclick="hits.push('next')">Next</button><script>var hits = [], often = 1;
function shove() { if (often-- > 0) { var b = document.createElement('button'); b.textContent = 'Clear all';
  b.onclick = b.onpointerdown = b.onmousedown = b.onpointerup = function (e) { hits.push(e.type); };
  over.append(b); } }
</script>""",
    # and one that puts something else where a box was
    "/shoves": """<title>Shoves</title><body style="margin:0"><style>button, input { display:block; width:400px;
height:60px }</style><div id=over></div><input id=i aria-label=Name><script>function shove() { over.innerHTML =
'<button onclick="document.title = 1">Clear all</button>'; }</script>""",
    "/hangs": "<p>words</p><script>while (true);</script>",
    "/opens": """<title>Opens</title><a href="/two" target=_blank>In a new tab</a>""",
    # Send stands 20 px above the foot of the window, in a page, in a box, in a frame, fixed, and at the very end
    "/low": """<title>Low</title><body style="margin:0"><div style="height:calc(100vh - 60px)"></div>
<button id=send style="height:40px">Send</button><div style="height:1500px"></div>""",
    "/lowbox": """<title>Low box</title><style>html, body { margin:0; height:100%; overflow:hidden }</style>
<div id=box style="height:100vh;overflow:auto"><div style="height:calc(100vh - 60px)"></div>
<button id=send style="height:40px">Send</button><div style="height:900px"></div></div>""",
    "/lowframe": """<title>Low frame</title><body style="margin:0"><div style="height:calc(100vh - 300px)"></div>
<iframe id=f src="{other}/lowinside" style="height:290px;border:0;width:400px"></iframe><div style="height:900px"></div>""",
    "/lowinside": """<body style="margin:0"><div style="height:240px"></div><button id=send style="height:40px">Send</button>""",
    "/lowfixed": """<title>Low fixed</title><body style="margin:0"><div style="height:2500px"></div>
<button id=send style="position:fixed;bottom:20px;left:20px;height:40px">Send</button>""",
    "/lowsticky": """<title>Low sticky</title><body style="margin:0"><div><div style="height:2500px"></div>
<button id=send style="position:sticky;bottom:20px;height:40px">Send</button></div>""",
    "/lowend": """<title>Low end</title><body style="margin:0"><div style="height:calc(100vh - 60px)"></div>
<button id=go style="height:40px" onclick="document.title = 'pressed'">Go on</button>""",
}


class Mouse:
    """What the compositor says of the mouse: at once, `late` seconds after it was asked, or nothing at all."""

    def __init__(self):
        self.at, self.late, self.silent = [100, 100], 0.0, False

    def __call__(self):
        if self.silent:
            return None
        time.sleep(self.late)
        return tuple(self.at)

    def flick(self, person, far: int = 300) -> None:
        """The person's mouse goes a long way: the compositor knows at once, the page sees it pass."""
        self.at[0] += far
        for i in range(1, 5):
            person.move(420 + far * i / 4, 300 + 10 * i)


@pytest.fixture(scope="module")
def proc():
    chrome = chromium.Chromium()
    try:
        chrome.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    yield chrome
    chrome.stop()


@pytest.fixture
def stage(home, proc, monkeypatch):
    yield from on_stage(proc, monkeypatch)


@pytest.fixture
def apart(home, monkeypatch):
    """A stage with a Chromium of its own, for a test that leaves a page hanging: two tabs of a site can share the
    process that hangs."""
    chrome = chromium.Chromium()
    try:
        chrome.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    try:
        yield from on_stage(chrome, monkeypatch)
    finally:
        chrome.stop()


def on_stage(proc, monkeypatch):
    monkeypatch.setattr(hands, "GRACE_S", 0.0)
    monkeypatch.setattr(hands, "WHEEL_GRACE_S", 0.0)
    monkeypatch.setattr(hands, "STILL_DWELL_S", 0.05)
    other, mouse = [""], Mouse()

    def page(path, query):
        if path == "/wait":
            time.sleep(1.5)
        if path not in PAGES:
            return 200, "<title>Waited</title>"
        return 200, "<!doctype html><html lang=en>" + PAGES[path].replace("{other}", other[0])
    made = Stage(proc, page, cursor=mouse)
    made.mouse, other[0] = mouse, made.other
    yield made
    made.close()


def refused(act) -> browserd.BrowserdError:
    with pytest.raises(browserd.BrowserdError) as e:
        act()
    return e.value


def hand_of(stage) -> hands.Hand:
    return stage.runner.call(lambda: stage.service.hands.hand)


# -- a mouse that moved, and a compositor that is slow to say so --

@pytest.mark.parametrize("how", ["quick", "late", "never", "silent", "silent from the start"])
def test_a_mouse_that_moved_stops_the_press_however_the_compositor_answers(stage, how):
    mouse = stage.mouse
    mouse.silent = how == "silent from the start"
    stage.open("/", still=False)
    ref, p = stage.ref("Add to basket"), stage.person()
    p.move(420, 300)
    time.sleep(0.2)
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    mouse.late, mouse.silent = {"late": 0.9, "never": 4.0}.get(how, 0.0), how.startswith("silent")
    began = time.monotonic()
    mouse.flick(p)
    e = refused(going.result)
    assert e.code == "taken" and e.went is None and time.monotonic() - began < 2.5
    time.sleep(0.3)
    assert stage.js("out.textContent") == "" and stage.state()["holder"] == "person"


@pytest.mark.parametrize("how", [0.0, 0.5, None])
def test_a_bump_of_the_mouse_holds_the_press_back_and_does_not_stop_it(stage, how):
    stage.open("/", still=False)
    ref, p = stage.ref("Add to basket"), stage.person()
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    stage.mouse.late, stage.mouse.silent = how or 0.0, how is None
    stage.mouse.at[0] += 4
    p.move(420, 300)
    p.move(424, 302)
    assert going.result()["done"] is True and stage.js("out.textContent") == "1 in the basket"
    assert stage.state()["holder"] == "machine"


def test_a_mouse_that_moves_while_the_act_begins_is_not_taken_for_one_at_rest(stage):
    """The act asks where the mouse is first. A slow answer is where the mouse has gone, not where it was."""
    stage.open("/", still=False)
    ref, p = stage.ref("Add to basket"), stage.person()
    stage.mouse.late = 0.6
    going = stage.doing(lambda: stage.hand("click", ref=ref))
    time.sleep(0.1)
    stage.mouse.flick(p)
    assert refused(going.result).code == "taken"
    assert stage.js("out.textContent") == ""


@pytest.mark.parametrize("late", [0.0, 0.9])
def test_words_and_keys_wait_for_the_compositor_too(stage, late):
    stage.open("/", still=False)
    text, p = stage.look(), stage.person()
    going = stage.doing(lambda: stage.hand("type", ref=stage.ref("Notes", text), text="word " * 100), when="type")
    until(lambda: len(stage.js("area.value")) > 5, 5, "the first words")
    stage.mouse.late = late
    stage.mouse.flick(p)
    wrote = len(stage.js("area.value"))
    assert refused(going.result).code == "taken"
    assert len(stage.js("area.value")) <= wrote + 20         # (what was on its way as the mouse began to move)


def in_front(stage) -> None:
    stage.proc.devtools.activate(stage.proc.devtools.new_tab(stage.site.base + "/two")["id"])


@pytest.mark.parametrize("what", ["click", "type"])
def test_another_tab_in_front_in_the_middle_of_an_act_stops_it(stage, what):
    """Nothing is pressed or written where nobody looks."""
    stage.open("/", still=False)
    text, mine = stage.look(), stage.tab
    act = {"click": {"ref": stage.ref("Add to basket", text)},
           "type": {"ref": stage.ref("Notes", text), "text": "word " * 200}}[what]
    going = stage.doing(lambda: stage.hand(what, **act), when=what)
    if what == "type":
        until(lambda: len(stage.js("area.value")) > 5, 5, "the first words")
    in_front(stage)
    assert refused(going.result).code == "taken" and stage.state()["why"] == "took"
    time.sleep(0.2)
    assert stage.js("out.textContent + (area.value.length < 900)", mine) == "true"


def test_another_tab_in_front_after_the_press_is_noticed_as_the_act_ends(stage):
    stage.open("/slow")
    ref = stage.ref("Add to basket")
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    until(lambda: stage.js("out.textContent") == "1", 5, "the press")
    in_front(stage)
    assert going.result()["done"] is True
    until(lambda: stage.state()["holder"] == "person", 2, "the person to have it")


# -- what had been done by then --

@pytest.mark.parametrize("what, act, went", [
    ("click", {"ref": "Add to basket"}, {"kind": "click", "name": "Add to basket"}),
    ("type", {"ref": "Your name", "text": "sesame"}, {"kind": "type", "name": "Your name"}),
    ("type", {"ref": "Find it", "text": "sesame", "enter": True}, {"kind": "key", "name": "Enter"}),
    ("key", {"key": "Enter"}, {"kind": "key", "name": "Enter"})])
def test_an_act_that_was_stopped_after_it_was_done_says_so(stage, what, act, went):
    stage.open("/slow")
    text, p = stage.look(), stage.person()
    if "ref" in act:
        act = {**act, "ref": stage.ref(act["ref"], text)}
    else:
        stage.js("q.focus()")
    going = stage.doing(lambda: stage.hand(what, **act), when=what)
    until(lambda: hand_of(stage).went == went, 5, "it to be done")
    p.key("a", "KeyA", 65, "a")
    e = refused(going.result)
    assert (e.code, str(e), e.went) == ("taken", "The person has the browser.", went)
    assert "sesame" not in str(e.went)
    assert refused(lambda: stage.hand("look")).went is None      # and only that act says it


def test_an_act_that_was_stopped_before_it_was_done_does_not_say_that_it_was(stage):
    stage.open("/", still=False)
    text, p = stage.look(), stage.person()
    for what, act in (("click", {"ref": "Add to basket"}), ("type", {"ref": "Name", "text": "x"})):
        args = {**act, "ref": stage.ref(act["ref"], text)}
        going = stage.doing(lambda what=what, args=args: stage.hand(what, **args), when=what)
        p.key("a", "KeyA", 65, "a")
        e = refused(going.result)
        assert (e.code, e.went) == ("taken", None)
        stage.open("/", still=False)
        text, p = stage.look(), stage.person()
    e = refused(lambda: stage.hand("click", ref="e999"))
    assert (e.code, e.went) == ("stale", None)


def test_the_end_says_it_too(stage):
    stage.open("/slow")
    ref = stage.ref("Add to basket")
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    until(lambda: stage.js("out.textContent") == "1", 5, "the press")
    stage.hand("end")
    e = refused(going.result)
    assert (e.code, e.went) == ("no_hand", {"kind": "click", "name": "Add to basket"})


# -- where the page goes, and who sent it there --

def back(p) -> None:
    """The Back button of the browser's own bar."""
    history = p.call("Page.getNavigationHistory")
    p.call("Page.navigateToHistoryEntry", entryId=history["entries"][history["currentIndex"] - 1]["id"])


@pytest.mark.parametrize("how", ["address", "reload", "back", "address inside the page"])
def test_a_page_the_person_goes_to_is_theirs_right_after_an_act_too(stage, how):
    stage.open("/two")
    stage.hand("open", url=stage.site.base + "/one")
    stage.hand("click", ref=stage.ref("Quiet"))
    p, two = stage.person(), stage.site.base + "/two"
    if how == "back":
        back(p)
    elif how == "reload":
        p.call("Page.reload")
    else:
        p.call("Page.navigate", url=two if how == "address" else stage.site.base + "/one#there")
    until(lambda: stage.state()["holder"] == "person", 1.5, "the person to have it")
    assert stage.state()["why"] == "took" and stage.refused("click", ref="e1").code == "taken"
    want = two if how in ("address", "back") else stage.site.base + "/one"
    until(lambda: [d.get("url") for d in stage.state()["did"]] == [want], 3, "the page they went to")


def test_a_page_the_person_goes_to_stops_a_glide(stage):
    stage.open("/", still=False)
    ref, p = stage.ref("Add to basket"), stage.person()
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    p.call("Page.navigate", url=stage.site.base + "/two")
    e = refused(going.result)
    assert (e.code, e.went) == ("taken", None)


@pytest.mark.parametrize("what", ["On to two", "Go back", "More", "Out of here", "Out unseen"])
def test_a_page_that_goes_somewhere_by_itself_after_a_press_is_not_the_person(stage, what):
    """Also from inside a frame of another site, and with its own history.back()."""
    stage.open("/two")
    stage.hand("open", url=stage.site.base + "/one")
    got = stage.hand("click", ref=stage.ref(what))
    assert "navigated" in got["happened"], got
    time.sleep(0.3)
    assert (stage.state()["holder"], stage.state()["did"]) == ("machine", [])
    stage.hand("open", url=stage.site.base + "/one#part")       # nor is one of ours that stays on the page
    stage.hand("open", url=stage.site.base + "/one#other")
    time.sleep(0.2)
    assert stage.state()["holder"] == "machine"
    stage.person().call("Page.navigate", url=stage.site.base + "/two")
    until(lambda: stage.state()["holder"] == "person", 1.5, "and the next one is theirs all the same")


@pytest.mark.parametrize("what", ["Save", "Shut"])
def test_a_page_that_goes_back_by_itself_long_after_a_press_is_not_the_person(stage, monkeypatch, what):
    """The page's own word is taken for it, however long ago the machine did something."""
    monkeypatch.setattr(hands, "BACK_S", 0.0)
    stage.open("/two")
    stage.hand("open", url=stage.site.base + "/late")
    assert stage.hand("click", ref=stage.ref(what))["done"] is True
    until(lambda: stage.js("document.title + location.search") == ("Two" if what == "Save" else "Late"), 4, "it to go")
    time.sleep(0.3)
    assert (stage.state()["holder"], stage.state()["did"]) == ("machine", [])
    stage.hand("open", url=stage.site.base + "/one")
    back(stage.person())
    until(lambda: stage.state()["holder"] == "person", 1.5, "and the button in the bar is theirs all the same")


def test_a_page_the_browser_had_kept_is_there_at_once(stage):
    """Nothing ever says that such a page has loaded, and nobody waits for that. What the machine does next does
    not make its own way back the person's either."""
    stage.open("/two")
    stage.hand("open", url=stage.site.base + "/late?")
    ref = stage.ref("Save")
    stage.js("window.setTimeout = function (f) { f(); }")
    began = time.monotonic()
    got = stage.hand("click", ref=ref)
    assert (got["happened"], got["page"]["title"]) == (["navigated"], "Two")
    for _ in range(3):
        assert stage.hand("look")["happened"] == []
    assert time.monotonic() - began < 3.0
    assert "PRESSED" in stage.hand("click", ref=stage.ref("Show all"))["page"]["title"]
    assert stage.state()["holder"] == "machine"


@pytest.mark.parametrize("who", ["machine", "person"])
def test_a_page_that_was_drawn_ahead_of_time_is_one_the_hands_are_on(stage, who):
    tab = stage.proc.devtools.new_tab(stage.site.base + "/ahead")
    stage.proc.devtools.activate(tab["id"])
    until(lambda: "/drawn" in stage.site.requests, 5, "the next page to be drawn")
    time.sleep(0.5)
    stage.begin()
    ref, p = stage.ref("On to the next"), stage.person(tab["id"])
    if who == "machine":
        got = stage.hand("click", ref=ref)
        assert (got["happened"], got["page"]["title"]) == (["navigated"], "Drawn")
        until(lambda: stage.js(HOSTS) == 1, 3, "the frame on it")
        assert stage.hand("click", ref=stage.ref("Show all"))["page"]["title"] == "PRESSED"
        assert stage.state()["holder"] == "machine"
        p.press("button")
        until(lambda: stage.state()["holder"] == "person", 1.5, "the person to be heard there")
    else:
        p.press("a")
        until(lambda: [d.get("url") for d in stage.state()["did"]] == [None, stage.site.base + "/drawn"], 3,
              "the page they went to")
        p.press("button")
        until(lambda: stage.state()["did"][-1].get("name") == "Show all", 2, "what they pressed there")
    stage.hand("end")
    assert stage.js(HOSTS, tab["id"]) == 0


# -- the button that waited --

def wait_at_send(stage, path="/letter"):
    stage.open(path)
    assert stage.hand("click", ref=stage.ref('"Send"'))["stop"] == {"why": "leaving", "button": "Send"}
    assert stage.state()["wants"] == "Send"
    return stage.person()


def ctrl_enter(p) -> None:
    p.call("Input.dispatchKeyEvent", type="rawKeyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13,
           modifiers=2)
    p.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13, modifiers=2)


GONE = {"did": "gone", "name": "Send"}


@pytest.mark.parametrize("how", ["sent with a key", "discarded", "put out of sight", "its page left"])
def test_a_button_that_goes_without_a_press_on_it_is_not_waited_for(stage, how):
    p = wait_at_send(stage)
    if how == "sent with a key":
        ctrl_enter(p)
        assert stage.js("document.title") == "SENT"
    elif how == "discarded":
        p.press("#away")
    else:
        p.key("a", "KeyA", 65, "a")
        stage.js("place.style.display = 'none'" if how == "put out of sight" else "location = '/two'")
    if how != "its page left":
        time.sleep(0.7)
        assert stage.state()["wants"] == "Send"             # (it could be drawn again)
    until(lambda: stage.state()["wants"] is None, 3, "nobody to wait for it")
    state = stage.state()
    assert (state["holder"], state["why"]) == ("person", "gone") and GONE in state["did"]
    until(lambda: stage.js(HOSTS) == 0, 2, "the pointer to go")


def test_a_button_in_a_frame_of_another_site_that_goes_is_noticed_too(stage):
    wait_at_send(stage, "/framed")
    x, y = stage.person().middle("#f")
    stage.person().click(x + 200, y + 80)
    until(lambda: stage.state()["holder"] == "person", 2, "their press")
    stage.js("f.remove()")
    until(lambda: stage.state()["wants"] is None, 3, "nobody to wait for it")
    assert stage.state()["why"] == "gone" and stage.state()["did"][-1] == GONE


@pytest.mark.parametrize("how", ["f.contentWindow.postMessage('go', '*')", "f.src = '/two'"])
def test_a_button_in_a_frame_goes_with_the_frame_round_that(stage, how):
    wait_at_send(stage, "/deep")
    stage.js(how)
    until(lambda: stage.state()["wants"] is None, 3, "nobody to wait for it")
    assert stage.state()["did"] == [GONE]


@pytest.mark.parametrize("name, shut, back", [
    ("Send", "pop.hidePopover()", "pop.showPopover()"),
    ("Post", "document.body.dataset.shut = 1", "delete document.body.dataset.shut")])
def test_a_button_that_is_put_out_of_sight_with_nothing_changed_round_it_is_noticed(stage, name, shut, back):
    stage.open("/pops")
    stage.js("pop.showPopover()" if name == "Send" else "0")
    assert stage.hand("click", ref=stage.ref(f'"{name}"'))["stop"]["button"] == name
    stage.js(shut)
    time.sleep(0.5)
    stage.js(back)              # not for long, and it goes on waiting
    time.sleep(handpage.GONE_S + 0.3)
    assert stage.state()["wants"] == name
    stage.js(shut)
    until(lambda: stage.state()["wants"] is None, 3, "nobody to wait for it")
    assert stage.state()["did"] == [{"did": "gone", "name": name}]


def test_what_the_machine_put_away_itself_is_no_riddle(stage):
    wait_at_send(stage)
    stage.hand("click", ref=stage.ref("Discard"))
    until(lambda: stage.state()["wants"] is None, 4, "nobody to wait for it")
    assert (stage.state()["holder"], stage.state()["why"], stage.state()["did"]) == ("machine", None, [])


def test_a_button_drawn_anew_goes_on_waiting_and_the_press_on_it_counts(stage):
    """Its name has marks in it that draw as nothing, which are not in the name the hands go by."""
    p = wait_at_send(stage)
    stage.js("draw('\\u202aSend\\u202c')")
    stage.js("place.style.marginTop = '90px'")
    time.sleep(handpage.GONE_S + 0.5)
    assert stage.state()["wants"] == "Send" and stage.state()["holder"] == "machine"
    y = p.middle("#send")[1]
    until(lambda: abs(stage.drawn()["pointer"]["y"] - y) < 2, 2, "the pointer to be on the new one")
    assert stage.drawn()["label"] == "Yours: Send"
    p.press("#send")
    until(lambda: stage.state()["why"] == "pressed", 2, "their press")
    assert stage.state()["wants"] is None and GONE not in stage.state()["did"]
    assert stage.js("document.title") == "SENT"


def test_another_button_of_the_same_name_does_not_take_its_place(stage):
    p = wait_at_send(stage)
    p.key("a", "KeyA", 65, "a")
    stage.js("send.insertAdjacentHTML('afterend', '<button hidden>Send</button>')")
    stage.open("/letter")
    stage.js("place.insertAdjacentHTML('afterend', '<button>Send</button>')")       # it was there before
    assert stage.hand("click", ref=stage.ref('"Send"'))["stop"]["button"] == "Send"
    ctrl_enter(stage.person())
    until(lambda: stage.state()["why"] == "gone", 3, "it to be gone")


# -- a page that was open before the hands were --

def borrowed(stage, path: str) -> None:
    tab = stage.proc.devtools.new_tab(stage.site.base + path)
    stage.proc.devtools.activate(tab["id"])
    until(lambda: stage.js("document.readyState", tab["id"]) == "complete", 5, "their page")
    stage.begin()
    assert stage.hand("look")["own"] is False and stage.tab == tab["id"]


@pytest.mark.parametrize("act", [lambda p: p.click(400, 300), lambda p: p.key("a", "KeyA", 65, "a"),
                                 lambda p: p.key("ArrowDown", "ArrowDown", 40)], ids=["press", "key", "arrow"])
def test_a_page_that_keeps_events_to_itself_does_not_hide_the_person(stage, act):
    borrowed(stage, "/hears")
    assert stage.hand("type", ref=stage.ref("Box"), text="mine")["done"] is True
    assert stage.hand("key", key="End")["done"] is True and stage.state()["holder"] == "machine"
    time.sleep(1.1)             # (a key let go just after the window got the keyboard may be another window's)
    act(stage.person())
    until(lambda: stage.state()["holder"] == "person", 1.5, "the person to have it")


def test_a_mouse_a_page_keeps_to_itself_is_noticed_too(stage):
    borrowed(stage, "/hears")
    assert stage.hand("click", ref=stage.ref("Hello"))["done"] is True
    stage.mouse.flick(stage.person())
    until(lambda: stage.state()["holder"] == "person", 1.5, "the person to have it")


def test_the_hands_stay_off_a_page_where_nobody_would_be_heard(stage):
    borrowed(stage, "/deaf")
    text = stage.look()
    for op, args in (("click", {"ref": stage.ref("Hello", text)}),
                     ("type", {"ref": stage.ref("Box", text), "text": "x"})):
        e = stage.refused(op, **args)
        assert e.code == "refused" and "keeps the mouse to itself" in str(e)
    assert stage.js("document.title + i.value") == "Deaf"


def test_in_a_page_of_the_hands_own_the_listener_comes_first(stage):
    """So one event of each gesture will do, and a key let go here that was pressed elsewhere says nothing."""
    stage.open("/two")
    stage.hand("open", url=stage.site.base + "/deaf")
    assert stage.hand("click", ref=stage.ref("Hello"))["page"]["title"] == "pressed"
    p = stage.person()
    p.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
    time.sleep(0.2)
    assert stage.state()["holder"] == "machine"
    p.click(400, 300)
    until(lambda: stage.state()["holder"] == "person", 1.5, "the person to have it")


# -- a page that changes under the machine's hands --

@pytest.mark.parametrize("key, on, then", [("Enter", "q", "ask()"), ("Space", "area", "ask()"),
                                           ("Backspace", "area", "days.focus()")])
def test_a_key_goes_where_it_was_judged_for_or_nowhere(stage, key, on, then):
    stage.open("/order", still=False)
    stage.js(f"{on}.focus()")
    going = stage.doing(lambda: stage.hand("key", key=key), when="key")
    stage.js(then)
    e = refused(going.result)
    assert (e.code, str(e), e.went) == ("page", hands.KEYS_MOVED, None)
    assert stage.js("document.title") == "Order"


def test_enter_after_the_words_goes_into_the_same_box_or_nowhere(stage):
    stage.open("/order?opens", still=False)
    e = refused(lambda: stage.hand("type", ref=stage.ref("Find it"), text="shoes", enter=True))
    assert (e.code, e.went) == ("page", {"kind": "type", "name": "Find it"})
    assert stage.js("document.title") == "Order"
    stage.open("/order", still=False)
    stage.hand("type", ref=stage.ref("Find it"), text="shoes", enter=True)
    assert stage.js("document.title") == "SEARCHED"


def test_a_key_that_took_away_what_it_was_pressed_in_was_pressed_all_the_same(stage, monkeypatch):
    stage.open("/order")
    stage.js("area.focus()")
    active, key = handtab.HandTab.active, handtab.HandTab.key

    async def gone(tab):
        raise handtab.Stale

    async def pressed(tab, *what):
        await key(tab, *what)
        monkeypatch.setattr(handtab.HandTab, "active", gone)
    monkeypatch.setattr(handtab.HandTab, "key", pressed)
    assert stage.hand("key", key="Tab")["happened"] == []
    monkeypatch.setattr(handtab.HandTab, "active", active)


def shoving(stage, monkeypatch, often: int) -> str:
    """The page moves everything after the last look and before the press: as late as anything can."""
    stage.open("/slips")
    ref, p, burst = stage.ref("Next"), stage.person(), cdp.Session.burst
    stage.js(f"often = {often}")
    done = threading.Event()

    def late(session, calls, sid=None):
        if len(calls) == 3 and calls[1][1].get("type") == "mousePressed":
            done.clear()
            threading.Thread(target=lambda: (p.evaluate("shove()"), done.set()), daemon=True).start()
            done.wait(3)
        return burst(session, calls, sid)
    monkeypatch.setattr(cdp.Session, "burst", late)
    return ref


def test_a_press_that_would_land_on_something_else_is_kept_from_the_page(stage, monkeypatch):
    ref = shoving(stage, monkeypatch, 1)
    got = stage.hand("click", ref=ref)              # and it is made again where the button is now
    assert got["done"] is True and stage.js("hits") == ["next"]
    assert stage.js("over.children.length") == 1
    stage.person().press("#over button")            # the person's own is never kept from anything
    assert stage.js("hits") == ["next", "pointerdown", "mousedown", "pointerup", "click"]


def test_a_page_that_never_keeps_still_is_not_pressed(stage, monkeypatch):
    ref = shoving(stage, monkeypatch, 99)
    e = refused(lambda: stage.hand("click", ref=ref))
    assert (e.code, str(e), e.went) == ("page", hands.RESTLESS, None)
    assert stage.js("hits") == [] and stage.state()["holder"] == "machine"


def test_the_press_that_puts_the_keyboard_on_a_box_is_looked_up_again_too(stage, monkeypatch):
    """The mouse is bumped and the compositor takes its time: what is under the pointer by then may be a button."""
    stage.open("/shoves", still=False)
    ref, p, focused = stage.ref("Name"), stage.person(), handtab.HandTab.focused

    async def bumped(tab, handle, el):
        monkeypatch.setattr(handtab.HandTab, "focused", focused)
        stage.mouse.late, stage.mouse.at[0] = 0.8, stage.mouse.at[0] + 4
        await asyncio.to_thread(p.move, 704, 501)
        stage.later(0.2, stage.js, "shove()")
        await asyncio.sleep(0.05)
        return await focused(tab, handle, el)
    p.move(700, 500)
    monkeypatch.setattr(handtab.HandTab, "focused", bumped)
    assert stage.hand("type", ref=ref, text="alex")["done"] is True
    assert stage.js("[document.title, i.value]") == ["Shoves", "alex"]


# -- letting go of a tab --

def test_a_page_that_is_busy_as_the_hands_end_loses_the_frame_when_it_is_free(stage):
    stage.open("/busy")
    p, tab = stage.person(), stage.tab
    assert stage.js(HOSTS) == 1
    stage.js("hang(3000)")
    time.sleep(0.1)
    began = time.monotonic()
    stage.hand("end")
    assert time.monotonic() - began < 2.8           # nobody waits for the page
    assert p.evaluate(HOSTS) == 0, tab


def test_a_frame_that_hangs_holds_up_nobody(apart):
    """A frame of another site is a process of its own. One that never answers costs its own answers and no more: not
    the end of the hands (the next ones have five seconds to begin), nor every question about the rest of the page."""
    apart.open("/busy")
    apart.js(f"document.body.append(Object.assign(document.createElement('iframe'), {{src: '{apart.other}/hangs'}}))")
    until(lambda: apart.runner.call(lambda: apart.service.hands.hand.tab.parents), 3, "the hands to know of the frame")
    time.sleep(0.5)
    began = time.monotonic()
    apart.hand("end")
    assert time.monotonic() - began < 2.8
    apart.begin()
    apart.look()
    for op in ("look", "read"):
        began = time.monotonic()
        apart.hand(op)
        assert time.monotonic() - began < 7


def test_the_hands_get_away_from_a_page_that_hangs(apart):
    apart.open("/busy")
    hung = apart.tab
    apart.js("hang(3e6)")
    time.sleep(0.2)
    apart.runner.call(lambda: apart.service.hands.hand.tab.stuck.add(None))     # (or finding out takes ten seconds)
    assert apart.refused("click", ref="e1").code == "stale" and apart.refused("look").code == "page"
    got = apart.hand("open", url=apart.site.base + "/two")
    assert got["page"]["title"] == "Two" and apart.tab != hung
    assert apart.hand("click", ref=apart.ref("Show all"))["page"]["title"] == "PRESSED"


def test_a_takeover_in_the_middle_of_a_change_of_tabs_closes_the_old_one_all_the_same(stage, monkeypatch):
    stage.open("/opens")
    ref, old, first = stage.ref("In a new tab"), hand_of(stage).tab, stage.tab
    closing, close = threading.Event(), handtab.HandTab.close

    async def slowly(tab):
        if tab is old:
            closing.set()
            await asyncio.sleep(0.3)
        await close(tab)
    monkeypatch.setattr(handtab.HandTab, "close", slowly)
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    assert closing.wait(5)
    stage.runner.call(lambda: stage.service.hands.hand.take("took"))
    e = refused(going.result)
    assert (e.code, e.went) == ("taken", {"kind": "click", "name": "In a new tab"})
    until(lambda: old.s.closed and old.s._reader.done(), 3, "the old connection to close")
    assert stage.js(HOSTS, first) == 0


# -- whose the page of a Slack setup is --

def test_the_page_of_a_slack_setup_is_the_persons_again_when_nobody_has_asked_about_it_for_a_while(
        stage, monkeypatch):
    stage.ask("open", url=stage.site.base + "/two")
    monkeypatch.setattr(service, "SETUP_S", 1.0)
    for _ in range(4):
        time.sleep(0.5)
        assert "Two" in stage.ask("read")["text"]           # the setup looks at its page
        stage.begin()
        assert "being connected" in str(stage.refused("look"))
    time.sleep(1.1)
    assert stage.hand("look")["page"]["title"] == "Two"
    assert "Two" in stage.ask("read")["text"]                # and "the page opened last" is still that one


# -- under the bar --

@pytest.mark.parametrize("path, where", [("/low", "send"), ("/lowbox", "send"), ("/lowframe", "f")])
@pytest.mark.parametrize("still", [True, False])
def test_what_waits_for_the_person_is_brought_out_from_under_the_bar(stage, path, where, still):
    stage.open(path, still=still)
    assert stage.hand("click", ref=stage.ref("Send"))["stop"]["button"] == "Send"
    foot = stage.js("innerHeight") - handtab.FOOT_PX
    time.sleep(0.5)
    end = stage.js(f"{where}.getBoundingClientRect().bottom") - (10 if where == "f" else 0)
    assert foot - 40 < end <= foot, "just above it, and no further"
    assert stage.drawn()["pointer"]["y"] < foot and stage.drawn()["label"] == "Yours: Send"


@pytest.mark.parametrize("path, scrolled", [("/lowfixed", 0), ("/lowsticky", 0), ("/lowend", 0)])
def test_what_cannot_be_brought_up_is_pressed_where_it_is(stage, path, scrolled):
    stage.open(path)
    if path == "/lowend":
        assert stage.hand("click", ref=stage.ref("Go on"))["page"]["title"] == "pressed"
    else:
        assert stage.hand("click", ref=stage.ref("Send"))["stop"]["button"] == "Send"
        y = stage.person().middle("#send")[1]
        assert abs(stage.drawn()["pointer"]["y"] - y) < 2 and y > stage.js("innerHeight") - handtab.FOOT_PX
    assert stage.js("scrollY") == scrolled


# -- the whole of it, at random --

def takeovers(stage, monkeypatch, rounds: int, seed: int) -> dict:
    """The person reaches for the page at random moments of a click, a glide and a typing. Notes when they were
    heard and everything the machine sent, by the same clock, and fails when anything went out after."""
    heard, out, tally = [], [], {"after the press": 0, "before it": 0}
    really_hears, puts = hands.Hand._heard, cdp.Session.burst

    def hears(hand, m):
        heard.append((time.monotonic(), m.get("k")))
        really_hears(hand, m)

    def burst(session, calls, sid=None):
        out.extend((time.monotonic(), method, params.get("type"))
                   for method, params in calls if method.startswith("Input."))
        return puts(session, calls, sid)
    monkeypatch.setattr(hands.Hand, "_heard", hears)
    monkeypatch.setattr(cdp.Session, "burst", burst)
    dice, mouse = random.Random(seed), stage.mouse
    reach = {"press": lambda p: p.click(700, 500), "key": lambda p: p.key("a", "KeyA", 65, "a"),
             "wheel": lambda p: p.wheel(700, 500), "move": mouse.flick}
    for i in range(rounds):
        cursor, act = ("quick", "late", "silent")[i % 3], ("move", "press", "key", "wheel")[i // 3 % 4]
        mouse.late, mouse.silent = 0.0, cursor == "silent"
        stage.open("/", still=False)
        text, p = stage.look(), stage.person()
        typing = dice.random() < 0.4
        ref = stage.ref("Notes" if typing else "Add to basket", text)
        del heard[:], out[:]
        going = stage.doing(lambda typing=typing, ref=ref: stage.hand(
            "type", ref=ref, text="some words of a letter " * 9) if typing else stage.hand("click", ref=ref))
        time.sleep(dice.random() * (1.6 if typing else 0.75))
        mouse.late = dice.uniform(0.2, 1.1) if cursor == "late" else 0.0
        reach[act](p)
        case = (i, cursor, act, "type" if typing else "click")
        try:
            going.result()
            done = True
        except browserd.BrowserdError as e:
            assert e.code == "taken", case
            done = False
        until(lambda: stage.state()["holder"] == "person", 3, f"the person to have it {case}")
        time.sleep(0.1)
        # A move is the person's from the first the page tells of it when the compositor can say how far it went,
        # and from the second when only the page can.
        told = [t for t, k in heard if k in ("press", "key", "wheel", "move")]
        first = told[1 if act == "move" and cursor == "silent" else 0]
        late = [(round(t - first, 4), method, kind) for t, method, kind in out if t > first]
        assert not late, f"{case}: {late}"
        pressed = any(kind == "mousePressed" for _t, _m, kind in out)
        if not typing:
            assert stage.js("out.textContent") == ("1 in the basket" if pressed else ""), case
        tally["after the press" if done or pressed else "before it"] += 1
    return tally


def test_nothing_of_the_machines_goes_out_after_the_person_was_heard(stage, monkeypatch):
    tally = takeovers(stage, monkeypatch, 12, seed=7)
    assert sum(tally.values()) == 12


# -- without a browser --

def test_a_burst_has_gone_out_when_it_returns():
    """So nothing that is heard after the last look at who has the browser can come before it."""
    class Wire:
        closed, sent = False, []

        async def recv(self):
            await asyncio.sleep(60)

        def send_now(self, text):
            self.sent.append(text)

        async def close(self):
            pass

    async def go():
        session = cdp.Session("T", Wire(), lambda *a: None)
        answers = session.burst([("One", {}), ("Two", {})])
        assert ['"One"' in Wire.sent[0], '"Two"' in Wire.sent[1], len(answers)] == [True, True, 2]
        await session.close()
    asyncio.run(go())


def test_the_guards_table_is_read_as_the_service_starts_and_not_for_the_first_hand(home, monkeypatch):
    read, load = [], leaving.load

    def slowly(*args):
        read.append(time.monotonic())
        time.sleep(0.3)
        return load(*args)
    monkeypatch.setattr(leaving, "load", slowly)
    chrome = FakeChrome().start()
    runner = ServiceThread(service.Service(devtools=browser.DevTools(port=chrome.port), connect=FakeConnect(),
                                           in_turn=lambda pid: False)).start()
    try:
        until(lambda: read, 2, "the table to be read with no hand there")
        browserd.request("hands_begin", hand=HAND)              # waits for that, and does not read beside it
        assert all(later - earlier >= 0.3 for earlier, later in itertools.pairwise(read))
    finally:
        runner.stop()
        chrome.stop()


def test_what_had_gone_out_reaches_whoever_asked():
    went = {"kind": "click", "name": "Add to basket"}
    for msg, want in (({"ok": False, "error": "No.", "code": "taken", "went": went}, went),
                      ({"ok": False, "error": "No.", "code": "taken"}, None),
                      ({"ok": False, "error": "No.", "code": "taken", "went": "yes"}, None)):
        with pytest.raises(browserd.BrowserdError) as e:
            browserd._result(msg)
        assert (e.value.went, e.value.code) == (want, "taken")
