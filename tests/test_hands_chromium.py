"""The browser hands against a real headless Chromium: what a look at a page gives, that a press lands and
where it does not, what is the person's, how fast they get the browser back, and that nothing of ours stays on
a page.

The person is a second DevTools connection to the same tab (browserd_fakes/hands_stage.py): its mouse and keys
are trusted input without the mark the machine's own carries, which is all the hands have to tell the two
apart. The pages are made up and served from here; "localhost" is another site to Chromium than "127.0.0.1",
so a frame from there is a process of its own. Skips when there is no Chromium. What needs no browser is in
test_hands.py. """

import asyncio
import time

import pytest
from browserd_fakes import chromium
from browserd_fakes.hands_stage import HOSTS, OVERLAY, Stage
from browserd_fakes.stage import until

from bombadil import browser, paths
from bombadil.browserd import client as browserd
from bombadil.browserd import handpage, hands, handtab, leaving, look

# What the page itself saw: every event that says somebody touched it, and what it was on.
HEARD = """<script>var heard = [];
['pointerdown', 'click', 'keydown', 'input', 'submit'].forEach(function (t) {
  addEventListener(t, function (e) {
    heard.push(t + ':' + (e.target.id || e.target.localName || '')); }, true); });</script>"""

KINDS = HEARD + """<title>Token maker</title><body style="margin:20px"><h1>Your tokens</h1>
<p>Make a <b>new</b> token <a href="/two?secret=1#part">or read more</a>.</p>
<button id=gen onclick="this.nextElementSibling.textContent = 'made ' + (++n)">Generate token</button>
<p id=out></p>
<label>Token name <input id=name></label> <input id=full value="old words" aria-label="Full box">
<input id=shut value=fixed readonly aria-label="Shut box"> <input type=email id=mail aria-label="Write to">
<input type=number id=num aria-label="How many">
<form><input type=password id=pw value=hunter22 aria-label=Password></form>
<form><input id=pin autocomplete=one-time-code value=918273 aria-label="From the text message"></form>
<textarea id=area aria-label=Notes>old words</textarea>
<div contenteditable id=rich aria-label=Editor style="border:1px solid;min-height:40px">Hello <b>you</b></div>
<select id=list aria-label=Country><option>France<option>Spain<option>Italy<option disabled>Atlantis</select>
<input type=date id=day aria-label=Until> <input type=checkbox id=tick aria-label=Weekly>
<div id=div onclick="document.title = 'div'">A bare box</div>
<span aria-hidden=true>not for reading</span><p style="display:none">not drawn</p>
<div id=shade></div><iframe src="/frame" title="Same site" style="width:300px;height:90px"></iframe>
<iframe title="Other site" src="{other}/frame" style="width:300px;height:90px"></iframe>
<div style="height:1500px"></div><button id=far onclick="document.title = 'far'">Far down</button>
<script>var n = 0, r = shade.attachShadow({mode: 'closed'}); r.innerHTML = '<button>In the shadow</button>';
r.firstChild.onclick = function () { document.title = 'shadow'; };</script>"""

SEND = HEARD + """<title>Write to the team</title><body style="margin:20px"><h1>Write</h1>
<label>Message <textarea id=area></textarea></label>
<button id=send onclick="document.title = 'SENT'">Send</button>
<button id=draft onclick="this.textContent = 'Saved'">Save draft</button> <a href="/two">Elsewhere</a>
<div style="height:1500px"></div>"""

PAGES = {
    "/": KINDS, "/send": SEND,
    "/two": HEARD + "<title>Page two</title><h1>Page two</h1><a href='/three'>On to three</a>",
    "/three": HEARD + "<title>Page three</title><h1>Page three</h1><button>Quiet</button>",
    "/frame": """<title>f</title><button onclick="document.body.append('pressed')">Frame button</button>
<input aria-label="Frame box"><iframe src="/inner" title=Inner style="width:200px;height:40px"></iframe>""",
    "/inner": "<button onclick=\"document.body.append('pressed')\">Inner button</button>",
    "/lid": """<title>Lid</title><button onclick="document.title = 'pressed'">Under the lid</button>
<div style="position:fixed;inset:0;background:#0008">Accept the lid first</div>""",
    "/half": """<title>Half</title>
<button style="width:300px;height:60px" onclick="document.title = 'pressed'">Wide</button>
<div style="position:absolute;left:120px;top:0;width:90px;height:90px;background:red"></div>""",
    "/opens": """<title>Opens</title><a href="/two" target=_blank>In a new tab</a>
<button onclick="open('/closes', 'w', 'width=300,height=200')">A small window</button>
<a href="/two" target=_blank rel="noopener noreferrer">Without a word</a>
<a href="/first" target=_blank>One that talks</a>""",
    "/closes": "<title>Closes</title><button onclick='window.close()'>Close me</button>",
    "/asks": """<title>Asks</title>
<button onclick="alert('Saved on 3 March'); document.title = 'after'">Say it</button>
<button onclick="document.title = 'said ' + confirm('Really go on?')">Ask me</button>
<button onclick="setTimeout(function () { alert('Late'); }, 700)">Say it late</button>""",
    "/first": "<script>alert('At once')</script><title>First</title>",
    "/count": """<title>Count</title><script>var n = 0;</script><button onclick="n++; alert('a')">Now</button>
<button onclick="n++; setTimeout(function () { alert('b'); }, 1)">Soon</button>
<button onclick="n++; setTimeout(function () { alert('c'); }, 380)">Later</button>""",
    "/talks": """<title>Talks</title><input id=i value=old aria-label=Loud
oninput="if (!window.d) { window.d = 1; alert('Too long'); }">""",
    "/prices": """<title>Prices</title><script>var n = 0;</script>
<select id=s aria-label=Currency onchange="n++; alert('Prices are now in ' + this.value)">
<option>USD<option>EUR</select> <input type=date id=d aria-label=Day onchange="n++; alert('Moved')">
<select id=c aria-label=Plan onchange="n++; if (!confirm('Sure?')) this.value = 'One'"><option>One<option>Two
</select>""",
    "/hangs": "<title>Hangs</title><button onclick='while (true) {}'>Hang</button>",
    "/loud": """<title>Loud</title><button>Quiet</button>
<script>setTimeout(function () { alert('Welcome'); }, 300)</script>""",
    "/finds": """<title>Finds</title><form action="/two" role=search>
<input type=search name=q aria-label="Find a page">
<button>Search</button></form>""",
    "/signs": """<title>Sign in</title><form><label>Name <input id=name></label>
<label>Password <input type=password id=pw></label><button>Sign in</button></form>""",
    "/files": """<title>Files</title><input type=file aria-label="A picture">
<button onclick="hid.click()">Choose a picture</button>
<input type=file id=hid style="display:none"><a href="/file" download>Get the table</a>""",
    "/file": "one,two",
    "/rows": """<title>Rows</title><div id=box tabindex=0 role=listbox aria-label="Long list"
style="height:200px;width:300px;overflow:auto"><div style="height:2000px">rows</div></div>""",
    "/again": """<title>Again</title>
<button onclick="document.open(); document.write('<title>Written</title>' +
'<h1>Written anew</h1><button>Quiet</button>'); document.close()">Write it again</button>""",
    "/modal": """<title>Modal</title><button onclick="m.showModal()">Open it</button>
<dialog id=m style="width:80%;height:80%">
<button onclick="m.close()">Close it</button></dialog>
<style>::backdrop { background: rgb(0, 0, 255) !important }</style>""",
    "/label": """<title>Label</title>
<label for=t style="display:inline-block;padding:4px">Agree to nothing</label>
<input type=checkbox id=t style="position:absolute;opacity:0;width:0;height:0">""",
    "/lines": """<title>Lines</title>
<div contenteditable id=e aria-label=Editor style="min-height:60px"><p>old</p></div>""",
    "/strict": """<meta http-equiv=Content-Security-Policy
content="default-src 'none'; require-trusted-types-for 'script'">
<title>Strict</title><button>Quiet</button>""",
    "/slides": """<title>Slides</title><button onclick="p.style.marginTop = '300px'">Move everything</button>
<p id=p>text</p><button onclick="setTimeout(function () { document.title = 'done'; }, 200)">Quiet</button>""",
    "/moves": """<title>Moves</title>
<button id=b style="position:absolute;left:40px;top:40px">Wanders off</button>
<script>var y = 40; setInterval(function () { if (y < 240) b.style.top = (y += 20) + 'px'; }, 50);
b.onclick = function () { document.title = 'caught'; };</script>""",
    "/swaps": """<title>Swaps</title>
<button id=b onpointermove="this.textContent = 'Send'" onclick="document.title = 'SENT'">
Next</button>""",
    "/spa": """<title>One page</title>
<button onclick="history.pushState({}, '', '/spa/inside'); document.title = 'Inside'">
Inside</button>""",
}


@pytest.fixture(scope="module")
def proc():
    chrome = chromium.Chromium()
    try:
        chrome.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    yield chrome
    chrome.stop()


def render(other: list):
    def page(path, query):
        if path.startswith("/spa/"):
            path = "/spa"
        if path not in PAGES:
            return 404, "<title>None</title>nothing"
        return 200, "<!doctype html><html lang=en>" + PAGES[path].replace("{other}", other[0])
    return page


@pytest.fixture
def make(home, proc, monkeypatch):
    made = []
    # nobody is watching here: most tests are about something else
    monkeypatch.setattr(hands, "STILL_DWELL_S", 0.05)

    def stage(chrome=None, **kw) -> Stage:
        other = [""]
        made.append(Stage(chrome or proc, render(other), **kw))
        other[0] = made[-1].other
        return made[-1]
    yield stage
    for s in made:
        s.close()


@pytest.fixture
def stage(make):
    return make()


@pytest.fixture
def another(proc):
    """`another(**how)`: a second Chromium, for a test that needs one of another kind or leaves it in a bad
    way."""
    made = []

    def start(**how) -> chromium.Chromium:
        made.append(chromium.Chromium(**how))
        return made[-1].start()
    yield start
    for chrome in made:
        chrome.stop()


def taken(stage, why="took", timeout=1.5):
    until(lambda: stage.state()["holder"] == "person", timeout, "the person to have the browser")
    state = stage.state()
    assert (state["why"], state["doing"]) == (why, None)
    return state


# -- a look at the page --

def test_a_look_names_what_can_be_pressed_in_every_frame_and_shadow_root(stage):
    stage.open("/")
    got = stage.hand("look")
    text = got["text"]
    for line in ('heading 1 "Your tokens"', 'link "or read more"', 'button "Generate token"',
                 'textbox "Token name"', "textbox \"Full box\" holding 'old words'", 'button "In the shadow"',
                 "textbox \"Editor\" holding 'Hello you'",
                 "combobox \"Country\" holding 'France' (closed) choices: \"France\", \"Spain\", \"Italy\"",
                 'date box "Until"', 'checkbox "Weekly" (not checked)', 'clickable "A bare box"',
                 'frame "Same site"', 'frame "Other site"', '(read-only)', 'button "Far down"'):
        assert line in text, text
    assert text.count('button "Frame button"') == 2 and text.count('button "Inner button"') == 2
    assert "not for reading" not in text and "not drawn" not in text and "bombadil" not in text
    assert got["links"] == [stage.site.base + "/two?secret=1#part"]
    assert got["own"] is True and got["untrusted"] is True and got["page"]["title"] == "Token maker"
    refs = [line.split("[")[1].split("]")[0] for line in text.splitlines() if "[e" in line]
    assert len(refs) == len(set(refs))


def test_what_is_in_a_password_or_a_code_box_is_never_in_a_look(stage):
    stage.open("/")
    text = stage.look()
    assert "hunter22" not in text and "918273" not in text and "•" not in text
    assert 'textbox "Password" (filled in, not shown)' in text
    assert 'textbox "From the text message" (filled in, not shown)' in text
    stage.js("pw.type = 'text'")            # "show password"
    assert "hunter22" not in stage.look() and "hunter22" not in stage.hand("read")["text"]


def test_a_look_can_ask_for_some_words(stage):
    stage.open("/")
    text = stage.look("generate token")
    assert "Generate token" in text and "Country" not in text
    inner = stage.look("inner button")
    assert 'frame "Same site"' in inner and "Generate" not in inner          # with what each is in
    assert stage.look("zebra crossing") == "(Nothing on the page has those words.)"


def test_a_name_stays_with_its_thing_and_is_old_once_the_page_has_gone(stage):
    stage.open("/")
    first = stage.look()
    ref = stage.ref("Generate token", first)
    stage.js("document.querySelector('h1').insertAdjacentHTML('afterend', '<button>New here</button>')")
    second = stage.look()
    assert stage.ref("Generate token", second) == ref and stage.ref("New here", second) not in first
    stage.hand("click", ref=stage.ref("or read more", second))
    e = stage.refused("click", ref=ref)
    assert (e.code, str(e)) == ("stale", "That is from an earlier look at the page. Look again.")
    assert not set(stage.look().split()) & {f"[{ref}]"}
    stage.hand("open", url=stage.site.base + "/")
    assert stage.refused("click", ref=ref).code == "stale"          # the same address is another page
    gone = stage.ref("Generate token")
    stage.js("gen.remove()")
    assert stage.refused("click", ref=gone).code == "stale"


def test_a_page_too_big_to_read_whole_still_gives_its_controls(stage, monkeypatch):
    monkeypatch.setattr(look, "TOO_BIG", 5)
    stage.open("/")
    text = stage.look()
    assert 'button "Generate token"' in text and "hunter22" not in text and "918273" not in text
    stage.hand("click", ref=stage.ref("Generate token", text))
    assert stage.js("out.textContent") == "made 1"


def test_reading_gives_the_words_of_the_page_in_pieces(stage, monkeypatch):
    stage.open("/")
    text = stage.hand("read")["text"]
    assert "Make a new token or read more." in text and "In the shadow" not in text
    assert "Frame button" in text and "not drawn" not in text and "hunter22" not in text
    monkeypatch.setattr(hands, "MAX_READ", 10)
    got = stage.hand("read", start=5)
    assert got["text"] == text[5:15] and got["left"] == len(text) - 15


# -- a press --

@pytest.mark.parametrize("what, js, want", [
    ("Generate token", "out.textContent", "made 1"), ("In the shadow", "document.title", "shadow"),
    ("Far down", "document.title", "far"), ("A bare box", "document.title", "div"),
    ("Weekly", "tick.checked", True),
    ("Frame button", "frames[0].document.body.innerText.includes('pressed')", True),
    ("Inner button", "frames[0].frames[0].document.body.innerText.includes('pressed')", True)])
def test_a_press_lands_on_the_thing_that_was_named(stage, what, js, want):
    stage.open("/")
    got = stage.hand("click", ref=stage.ref(what))
    assert (got["done"], got["stop"], got["happened"]) == (True, None, [])
    assert stage.js(js) == want
    assert stage.state()["holder"] == "machine"


def test_a_press_lands_in_a_frame_of_another_site_and_in_a_frame_inside_that(stage):
    stage.open("/")
    text = stage.look()
    for name in ("Frame button", "Inner button"):
        line = [ln for ln in text.splitlines() if name in ln][1]
        assert stage.hand("click", ref=line.split("[")[1].split("]")[0])["done"] is True
    text = stage.hand("read")["text"]
    assert text.count("pressed") == 2, text
    # not in the one of this site
    assert stage.js("frames[0].document.body.innerText.includes('pressed')") is False


def test_the_answer_says_when_nothing_happened(stage):
    stage.open("/three")
    assert stage.hand("click", ref=stage.ref("Quiet"))["happened"] == ["not_changed"]


def test_something_over_the_thing_is_said_and_not_pressed(stage):
    stage.open("/lid")
    e = stage.refused("click", ref=stage.ref("Under the lid"))
    assert (e.code, str(e)) == ("covered", "Something else on the page covers that.")
    assert stage.js("document.title") == "Lid"
    # a sticker over the middle leaves the rest to press
    stage.hand("open", url=stage.site.base + "/half")
    assert stage.hand("click", ref=stage.ref("Wide"))["page"]["title"] == "pressed"


def test_a_tick_box_drawn_by_its_label_is_pressed_through_it(stage):
    stage.open("/label")
    assert stage.hand("click", ref=stage.ref("checkbox"))["done"] is True and stage.js("t.checked") is True


def test_a_thing_that_moves_is_pressed_where_it_is(stage):
    stage.open("/moves", still=False)
    assert stage.hand("click", ref=stage.ref("Wanders off"))["page"]["title"] == "caught"


def test_a_link_goes_to_its_page_and_the_frame_and_the_hands_with_it(stage):
    stage.open("/")
    got = stage.hand("click", ref=stage.ref("or read more"))
    assert got["happened"] == ["navigated"] and got["page"]["title"] == "Page two" and got["own"] is True
    until(lambda: (stage.drawn() or {}).get("frame") == 1, 3, "the frame on the new page")
    got = stage.hand("click", ref=stage.ref("On to three"))
    assert got["page"]["title"] == "Page three" and stage.state()["holder"] == "machine"


def test_a_page_that_changes_its_own_address_is_a_new_address_and_the_same_names(stage):
    stage.open("/spa")
    ref = stage.ref("Inside")
    got = stage.hand("click", ref=ref)
    assert got["happened"] == ["navigated"] and got["page"]["url"].endswith("/spa/inside")
    assert stage.hand("click", ref=ref)["done"] is True


def test_a_press_that_opens_a_tab_takes_the_hands_there(stage):
    stage.open("/opens")
    first = stage.tab
    for link in ("In a new tab", "Without a word"):
        got = stage.hand("click", ref=stage.ref(link))
        assert "new_tab" in got["happened"] and got["page"]["title"] == "Page two" and got["own"] is True
        assert stage.tab != first
        # nothing of ours is left on the old one
        assert stage.js(HOSTS, first) == 0 and stage.js(HOSTS) == 1
        assert stage.hand("click", ref=stage.ref("On to three"))["page"]["title"] == "Page three"
        stage.open("/opens")
        first = stage.tab


def test_a_window_that_closes_itself_gives_the_page_before_it_back(stage):
    stage.open("/opens")
    first = stage.tab
    assert "new_tab" in stage.hand("click", ref=stage.ref("A small window"))["happened"]
    got = stage.hand("click", ref=stage.ref("Close me"))
    assert got["done"] is True and got["page"]["title"] == "Opens" and stage.tab == first
    assert stage.state()["holder"] == "machine"
    assert "In a new tab" in stage.look()


def test_a_download_is_said_and_the_page_stays(stage):
    stage.open("/files")
    got = stage.hand("click", ref=stage.ref("Get the table"))
    assert got["done"] is True and "download" in got["happened"] and got["page"]["title"] == "Files"


def test_a_page_written_anew_is_still_watched(stage):
    stage.open("/again")
    assert stage.hand("click", ref=stage.ref("Write it again"))["done"] is True
    until(lambda: (stage.drawn() or {}).get("frame") == 1, 3, "the frame on the page as it is now")
    assert stage.hand("click", ref=stage.ref("Quiet"))["done"] is True
    assert stage.state()["holder"] == "machine"
    stage.person().press("button")
    taken(stage)


def test_an_address_that_does_not_answer_is_said(stage):
    stage.begin()
    e = stage.refused("open", url=f"http://127.0.0.1:{chromium.free_port()}/")
    assert (e.code, str(e)) == ("page", "That page did not open.")
    assert stage.hand("open", url=stage.site.base + "/two")["page"]["title"] == "Page two"
    assert stage.refused("open", url=f"http://127.0.0.1:{chromium.free_port()}/").code == "page"


# -- typing --

@pytest.mark.parametrize("what, js, text, want", [
    ("Token name", "document.getElementById('name').value", "my token", "my token"),
    ("Full box", "full.value", "my token", "my token"), ("Full box", "full.value", "", ""),
    ("Token name", "document.getElementById('name').value", "one\ntwo", "one two"),
    ("Write to", "mail.value", "alex@example.com", "alex@example.com"), ("How many", "num.value", "42", "42"),
    ("Notes", "area.value", "two\nlines", "two\nlines"),
    ("Editor", "rich.innerText.trim()", "new words", "new words"),
    ("Country", "list.value", "spain", "Spain"), ("Country", "list.value", "ita", "Italy"),
    ("Until", "day.value", "2026-12-31", "2026-12-31")])
def test_words_go_into_every_kind_of_box_in_the_place_of_what_was_there(stage, what, js, text, want):
    stage.open("/")
    got = stage.hand("type", ref=stage.ref(what), text=text)
    assert got["done"] is True and got["stop"] is None
    assert stage.js(js) == want
    assert stage.state()["holder"] == "machine"


@pytest.mark.parametrize("what, js, want", [("Full box", "full.value", "old words and more"),
                                            ("Notes", "area.value", "old words and more"),
                                            ("Editor", "rich.innerText.trim()", "Hello you and more")])
def test_words_can_go_after_what_is_there(stage, what, js, want):
    stage.open("/")
    stage.hand("type", ref=stage.ref(what), text=" and more", add=True)
    assert stage.js(js) == want


def test_lines_are_lines_in_an_editor(stage):
    stage.open("/lines")
    stage.hand("type", ref=stage.ref("Editor"), text="one\ntwo\n\nthree")
    lines = stage.js("[].map.call(e.children, function (p) { return p.textContent; }).join('|')")
    assert lines == "one|two||three"


def test_words_go_into_a_box_of_a_frame_of_another_site(stage):
    stage.open("/")
    line = [ln for ln in stage.look().splitlines() if "Frame box" in ln][1]
    stage.hand("type", ref=line.split("[")[1].split("]")[0], text="over there")
    boxes = [ln for ln in stage.look().splitlines() if "Frame box" in ln]
    assert "over there" not in boxes[0] and "holding 'over there'" in boxes[1]


def test_the_words_are_seen_to_be_written(stage):
    stage.open("/", still=False)
    stage.hand("type", ref=stage.ref("Token name"), text="a name of some length")
    assert stage.js("heard.filter(function (h) { return h === 'input:name'; }).length") > 5
    assert stage.js("document.getElementById('name').value") == "a name of some length"


def test_what_is_no_box_or_takes_no_words_is_refused(stage):
    stage.open("/")
    text = stage.look()
    e = stage.refused("type", ref=stage.ref("Generate token", text), text="x")
    assert (e.code, str(e)) == ("not_field", "That is not a box to type in.")
    assert stage.refused("type", ref=stage.ref("Shut box", text), text="x").code == "not_field"
    assert stage.js("shut.value") == "fixed"
    e = stage.refused("type", ref=stage.ref("Country", text), text="Atlantis")
    assert (e.code, str(e)) == ("not_found", "There is no such choice in that list.")
    e = stage.refused("type", ref=stage.ref("Until", text), text="next week")
    assert (e.code, str(e)) == ("bad_request", "That box takes a value like 2026-12-31.")
    assert stage.refused("click", ref=stage.ref("Country", text)).code == "bad_request"
    assert stage.js("list.value + day.value") == "France"


@pytest.mark.parametrize("path, what, why", [("/signs", "Password", "signin"), ("/signs", "Name", "signin"),
                                             ("/", "From the text message", "code"),
                                             ("/files", "A picture", "file")])
def test_a_sign_in_a_code_and_a_file_are_the_persons(stage, path, what, why):
    stage.open(path)
    held = "[].map.call(document.querySelectorAll('input'), function (i) { return i.value; }).join()"
    before = stage.js(held)
    got = stage.hand("type", ref=stage.ref(what), text="not for the page")
    assert got["done"] is False and got["stop"] == {"why": why, "button": ""}
    taken(stage, why)
    assert stage.js(held) == before
    until(lambda: stage.js(HOSTS) == 0, 2, "the frame to go")
    e = stage.refused("look")
    assert (e.code, str(e)) == ("taken", "The person has the browser.")


# -- keys and scrolling --

def test_enter_starts_a_search(stage):
    stage.open("/finds")
    got = stage.hand("type", ref=stage.ref("Find a page"), text="hills", enter=True)
    assert got["done"] is True and got["happened"] == ["navigated"] and got["page"]["title"] == "Page two"
    assert "q=hills" in got["page"]["url"]


def test_enter_in_a_message_is_the_persons(stage):
    """In many a chat Enter sends. The words stay in the box, and the pointer says whose the key is."""
    stage.open("/send")
    got = stage.hand("type", ref=stage.ref("Message"), text="Good morning", enter=True)
    assert got["done"] is False and got["stop"] == {"why": "leaving", "button": "Enter"}
    assert stage.js("area.value") == "Good morning" and "keydown:area" not in stage.js("heard")
    assert stage.state()["wants"] == "Enter" and stage.drawn()["label"] == "Yours: Enter"
    assert stage.hand("key", key="Enter")["stop"]["why"] == "leaving"
    stage.person().key("Enter", "Enter", 13, "\r")
    until(lambda: stage.state()["why"] == "pressed", 2, "their Enter to be noticed")
    assert stage.state()["wants"] is None and stage.js("area.value") == "Good morning\n"


def test_keys_go_to_what_has_the_keyboard(stage):
    stage.open("/")
    stage.hand("type", ref=stage.ref("Full box"), text="abc")
    assert stage.hand("key", key="Backspace")["done"] is True and stage.js("full.value") == "ab"
    stage.hand("key", key="Tab")
    assert stage.js("document.activeElement.id") == "shut"
    stage.hand("key", key="Shift+Tab")
    assert stage.js("document.activeElement.id") == "full"
    stage.js("tick.focus()")
    stage.hand("key", key="Space")
    assert stage.js("tick.checked") is True and stage.state()["holder"] == "machine"
    stage.js("gen.focus()")
    stage.hand("key", key="Enter")
    assert stage.js("out.textContent") == "made 1"


def test_enter_on_a_button_that_reaches_people_is_the_persons(stage):
    stage.open("/send")
    for key in ("Enter", "Space"):
        stage.js("send.focus()")
        assert stage.hand("key", key=key)["stop"] == {"why": "leaving", "button": "Send"}
    assert stage.js("document.title") == "Write to the team" and "keydown:send" not in stage.js("heard")


def test_the_page_and_a_box_on_it_scroll(stage):
    stage.open("/")
    assert stage.hand("scroll", to="down")["happened"] == [] and stage.js("scrollY") > 300
    stage.hand("scroll", to="bottom")
    assert stage.js("scrollY + innerHeight >= document.documentElement.scrollHeight - 2") is True
    assert stage.hand("scroll", to="down")["happened"] == ["not_changed"]
    stage.hand("scroll", to="up")
    stage.hand("scroll", to="top")
    assert stage.js("scrollY") == 0
    stage.hand("open", url=stage.site.base + "/rows")
    stage.hand("scroll", to="down", ref=stage.ref("Long list"))
    assert stage.js("box.scrollTop") > 100 and stage.state()["holder"] == "machine"


# -- what a page says in a dialog --

def test_an_alert_is_read_and_put_away_and_the_press_goes_on(stage, monkeypatch):
    monkeypatch.setattr(hands, "ALERT_S", 0.3)
    stage.open("/asks")
    got = stage.hand("click", ref=stage.ref("Say it"))
    assert got["done"] is True and "alert" in got["happened"] and got["alert"] == "Saved on 3 March"
    assert got["page"]["title"] == "after" and stage.state()["holder"] == "machine"


def test_an_alert_nobody_asked_for_does_not_stop_the_next_act(stage, monkeypatch):
    monkeypatch.setattr(hands, "ALERT_S", 0.3)
    stage.open("/asks")
    stage.hand("click", ref=stage.ref("Say it late"))
    until(lambda: stage.runner.call(lambda: stage.service.hands.hand.tab.dialog), 3, "the late alert")
    got = stage.hand("look")
    assert got["alert"] == "Late" and "Say it late" in got["text"]


def test_a_page_that_talks_while_it_opens_is_opened_all_the_same(stage, monkeypatch):
    monkeypatch.setattr(hands, "ALERT_S", 0.3)
    stage.begin()
    got = stage.hand("open", url=stage.site.base + "/loud")
    assert got["done"] is True
    assert "Quiet" in stage.look()


def test_a_page_that_talks_before_the_hands_are_there_is_the_persons_to_answer(stage, monkeypatch):
    monkeypatch.setattr(handtab, "OPEN_S", 1.0)
    stage.begin()
    e = stage.refused("open", url=stage.site.base + "/first")
    said = "That page does not answer. It may be showing a message that waits for the user."
    assert (e.code, str(e)) == ("page", said)
    stage.open("/opens")
    got = stage.hand("click", ref=stage.ref("One that talks"))
    assert got["done"] is False and got["stop"] == {"why": "dialog", "button": ""}
    taken(stage, "dialog")


def test_a_press_is_never_made_twice_over_an_alert(stage, monkeypatch):
    monkeypatch.setattr(hands, "ALERT_S", 0.2)
    stage.open("/count")
    for i, name in enumerate(("Now", "Soon", "Later"), 1):
        got = stage.hand("click", ref=stage.ref(name))
        assert got["done"] is True and stage.js("n") == i, name
    stage.open("/talks")            # and words are written once, whatever the page has to say about them
    got = stage.hand("type", ref=stage.ref("Loud"), text=" and more", add=True)
    assert got["done"] is True and got["alert"] == "Too long" and stage.js("i.value") == "old and more"


def test_a_choice_is_made_once_whatever_the_page_says_about_it(stage, monkeypatch):
    monkeypatch.setattr(hands, "ALERT_S", 0.2)
    stage.open("/prices")
    got = stage.hand("type", ref=stage.ref("Currency"), text="EUR")
    assert (got["done"], got["alert"]) == (True, "Prices are now in EUR")
    assert (stage.js("n"), stage.js("s.value")) == (1, "EUR")
    got = stage.hand("type", ref=stage.ref("Day"), text="2027-01-04")
    assert (got["done"], got["alert"]) == (True, "Moved")
    assert (stage.js("n"), stage.js("d.value")) == (2, "2027-01-04")
    stage.person().call("Page.enable")
    got = stage.hand("type", ref=stage.ref("Plan"), text="Two")         # a question is the person's
    assert (got["done"], got["stop"]) == (False, {"why": "dialog", "button": ""})
    taken(stage, "dialog")
    stage.person().call("Page.handleJavaScriptDialog", accept=False)
    assert (stage.js("n"), stage.js("c.value")) == (3, "One")


def test_an_alert_that_comes_right_before_a_choice_does_not_count_as_the_choice(stage, monkeypatch):
    monkeypatch.setattr(hands, "ALERT_S", 0.2)
    stage.open("/prices")
    steady, person, said = hands.Hand._steady, stage.person(), []

    async def and_then_it_talks(hand, *given):
        sure = await steady(hand, *given)
        if not said:
            said.append(1)
            await asyncio.to_thread(person.evaluate, "setTimeout(function () { alert('Late'); }, 0)")
            while hand.tab.dialog is None:
                await asyncio.sleep(0.01)
        return sure
    monkeypatch.setattr(hands.Hand, "_steady", and_then_it_talks)
    got = stage.hand("type", ref=stage.ref("Currency"), text="EUR")
    assert said and got["done"] is True and stage.js("s.value") == "EUR" and stage.js("n") == 1


def test_a_page_that_hangs_is_said_and_can_be_left(another, make, monkeypatch):
    stage = make(another())
    monkeypatch.setattr(handtab, "PRESS_S", 0.5)
    monkeypatch.setattr(handtab, "CALL_S", 1.0)
    monkeypatch.setattr(handtab, "STUCK_S", 0.3)
    monkeypatch.setattr(handtab, "SETTLE_S", 2.0)
    stage.open("/hangs")
    assert stage.hand("click", ref=stage.ref("Hang"))["happened"] == ["still_loading"]
    e = stage.refused("look")
    assert (e.code, str(e)) == ("page", "The page did not answer.")
    began = time.monotonic()
    assert stage.hand("end") == {} and time.monotonic() - began < 4


def test_a_question_is_the_persons_and_stays_on_the_screen(stage):
    stage.open("/asks")
    p = stage.person()
    p.call("Page.enable")
    got = stage.hand("click", ref=stage.ref("Ask me"))
    assert got["done"] is False and got["stop"] == {"why": "dialog", "button": ""}
    assert got["alert"] == "Really go on?"
    taken(stage, "dialog")
    p.call("Page.handleJavaScriptDialog", accept=True)
    until(lambda: stage.js("document.title") == "said true", 2, "their answer")
    until(lambda: stage.js(HOSTS) == 0, 2, "the frame to go once the page answers again")


def test_a_file_chooser_is_the_persons(stage):
    stage.open("/files")
    got = stage.hand("click", ref=stage.ref("Choose a picture"))
    assert got["done"] is False and got["stop"] == {"why": "file", "button": ""}
    taken(stage, "file")
    caught = stage.runner.call(lambda: stage.service.hands.hand.tab)
    caught.chooser = False
    time.sleep(0.2)
    stage.person().press("button")          # theirs opens: it is not caught any more
    time.sleep(0.4)
    assert caught.chooser is False


# -- the button that reaches other people --

def test_the_hands_stop_at_send_with_the_pointer_on_it(stage):
    stage.open("/send", still=False)
    got = stage.hand("click", ref=stage.ref("Send"))
    assert got["done"] is False and got["stop"] == {"why": "leaving", "button": "Send"}
    state = stage.state()
    assert (state["holder"], state["wants"], state["why"]) == ("machine", "Send", None)
    time.sleep(1.6)                     # longer than a label stays: this one waits
    drawn, (x, y) = stage.drawn(), stage.person().middle("#send")
    assert drawn["label"] == "Yours: Send" and drawn["pointer"]["seen"] == 1 and drawn["ring"]["seen"] == 1
    assert abs(drawn["pointer"]["x"] - x) < 2 and abs(drawn["pointer"]["y"] - y) < 2
    assert stage.js("document.title") == "Write to the team"
    assert stage.js("heard.filter(function (h) { return h.endsWith(':send'); })") == []


def test_the_person_pressing_it_themselves_is_noticed(stage):
    stage.open("/send")
    stage.hand("click", ref=stage.ref("Send"))
    stage.person().press("#send")
    until(lambda: stage.state()["why"] == "pressed", 2, "their press")
    state = stage.state()
    assert state["holder"] == "person" and state["wants"] is None
    assert state["did"] == [{"kind": "click", "name": "Send"}]
    assert stage.js("document.title") == "SENT"
    until(lambda: stage.js(HOSTS) == 0, 2, "the pointer to go")


def test_the_machine_may_do_other_things_while_a_button_waits(stage):
    stage.open("/send")
    text = stage.look()
    stage.hand("click", ref=stage.ref("Send", text))
    assert stage.hand("click", ref=stage.ref("Save draft", text))["done"] is True
    assert stage.state()["wants"] == "Send" and stage.js("draft.textContent") == "Saved"
    x, _ = stage.person().middle("#send")
    until(lambda: abs(stage.drawn()["pointer"]["x"] - x) < 2, 3, "the pointer to go back to it")
    assert stage.drawn()["label"] == "Yours: Send"
    stage.hand("click", ref=stage.ref("Elsewhere", text))
    assert stage.state()["wants"] is None               # its page has gone


def test_the_pointer_stays_on_the_button_for_the_person_who_takes_the_page(stage):
    stage.open("/send")
    stage.hand("click", ref=stage.ref("Send"))
    p = stage.person()
    p.key("a", "KeyA", 65, "a")
    taken(stage)
    until(lambda: stage.drawn()["frame"] == 0, 2, "the frame to fade")
    assert stage.drawn()["label"] == "Yours: Send" and stage.state()["wants"] == "Send"
    y = stage.drawn()["pointer"]["y"]
    stage.js("send.parentNode.style.marginTop = '60px'")        # it goes along when the page moves
    until(lambda: abs(stage.drawn()["pointer"]["y"] - y - 40) < 3, 2, "the pointer to go along")
    stage.js("scrollTo(0, 800)")
    until(lambda: stage.drawn()["pointer"]["seen"] == 0, 2, "nothing to point at")
    stage.js("scrollTo(0, 0)")
    until(lambda: stage.drawn()["pointer"]["seen"] == 1, 2, "the pointer to be back")
    p.press("#send")
    until(lambda: stage.state()["why"] == "pressed", 2, "their press")
    assert stage.js("document.title") == "SENT"


def test_a_button_that_turns_into_send_under_the_pointer_is_not_pressed(stage):
    """What is under the point is judged again once the mouse is there, and again with nothing between that
    and the press."""
    seen, change = [], []
    table = leaving.Table(leaving.BUILT_IN)

    class Guard:
        def click(self, target):
            seen.append(target.name)
            if len(seen) == 2 and change:
                change.pop().evaluate("b.textContent = 'Send'")
            return table.click(target)
    stage.service.hands.guard = Guard()
    stage.open("/swaps")                # it says Send as soon as the mouse is over it
    got = stage.hand("click", ref=stage.ref("Next"))
    assert seen == ["Next", "Send"]
    assert got["stop"] == {"why": "leaving", "button": "Send"} and stage.js("document.title") == "Swaps"
    stage.open("/swaps")
    stage.js("b.onpointermove = null")
    del seen[:]
    ref = stage.ref("Next")
    change.append(stage.person())
    got = stage.hand("click", ref=ref)
    assert seen == ["Next", "Next", "Send"]
    assert got["stop"] == {"why": "leaving", "button": "Send"} and stage.js("document.title") == "Swaps"


def test_a_guard_that_breaks_holds_everything_back(stage):
    class Guard:
        def click(self, target):
            raise RuntimeError("no table")
        enter = typing = opening = click
    stage.open("/")
    stage.runner.call(lambda: setattr(stage.service.hands.hand, "guard", Guard()))
    got = stage.hand("click", ref=stage.ref("Generate token"))
    assert got["stop"] == {"why": "unreadable", "button": ""} and stage.js("out.textContent") == ""
    assert stage.state()["wants"] == "this button" and stage.drawn()["label"] == "Yours: this button"
    assert stage.refused("open", url=stage.site.base + "/two").code == "refused"


def test_the_real_table_stops_the_same_presses(make):
    stage = make(guard=leaving.load(paths.leaving_table()))
    stage.open("/send")
    assert stage.hand("click", ref=stage.ref("Save draft"))["done"] is True
    assert stage.hand("click", ref=stage.ref('"Send"'))["stop"] == {"why": "leaving", "button": "Send"}
    e = stage.refused("open", url="https://calendar.google.com/calendar/event?action=RESPOND&eid=1&rst=1")
    assert e.code == "refused"


# -- the person takes it --

def move(p):
    p.move(300, 300)
    p.move(320, 330)


@pytest.mark.parametrize("act", [lambda p: p.click(500, 500), lambda p: p.key("a", "KeyA", 65, "a"),
                                 lambda p: p.wheel(400, 400), move], ids=["press", "key", "wheel", "move"])
def test_the_person_reaching_for_the_page_has_it_at_once(stage, monkeypatch, act):
    monkeypatch.setattr(hands, "GRACE_S", 0.0)
    monkeypatch.setattr(hands, "WHEEL_GRACE_S", 0.0)
    stage.open("/three")
    began = time.monotonic()
    act(stage.person())
    taken(stage, timeout=1.0)
    assert time.monotonic() - began < 1.0
    until(lambda: stage.js(HOSTS) == 0, 2, "the frame to go")
    assert stage.refused("click", ref="e1").code == "taken"


def test_a_modifier_alone_a_bump_and_a_pages_own_events_are_not_the_person(stage, monkeypatch):
    monkeypatch.setattr(hands, "GRACE_S", 0.0)
    stage.open("/three")
    p = stage.person()
    p.key("Shift", "ShiftLeft", 16)
    p.key("Control", "ControlLeft", 17)
    p.move(300, 300)
    p.move(304, 303)
    stage.js("""['pointerdown', 'keydown', 'wheel', 'click'].forEach(function (t) {
      document.body.dispatchEvent(new Event(t, {bubbles: true})); });
      document.querySelector('button').click()""")
    time.sleep(0.4)
    assert stage.state()["holder"] == "machine"


@pytest.mark.parametrize("act", [lambda p: p.click(500, 500), lambda p: p.key("a", "KeyA", 65, "a"),
                                 lambda p: p.wheel(400, 400)], ids=["press", "key", "wheel"])
def test_a_press_a_key_and_the_wheel_stop_a_glide_on_its_way(stage, act):
    stage.open("/", still=False)
    ref, p = stage.ref("Generate token"), stage.person()
    time.sleep(0.4)
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    act(p)
    with pytest.raises(browserd.BrowserdError) as e:
        going.result(3)
    assert e.value.code == "taken"
    taken(stage)
    time.sleep(0.7)                     # as long as the glide and the press would have taken
    assert stage.js("out.textContent") == ""


def test_a_press_stops_typing_in_the_middle_of_it(stage):
    stage.open("/", still=False)
    ref, words = stage.ref("Notes"), "word " * 60
    going = stage.doing(lambda: stage.hand("type", ref=ref, text=words), when="type")
    until(lambda: 5 < len(stage.js("area.value")), 5, "the first words")
    stage.person().click(500, 20)
    with pytest.raises(browserd.BrowserdError) as e:
        going.result(3)
    assert e.value.code == "taken"
    wrote = stage.js("area.value")
    time.sleep(0.4)
    assert stage.js("area.value") == wrote and len(wrote) < len(words)


def test_the_person_pressing_in_a_frame_of_another_site_has_it_too(stage):
    stage.open("/")
    x, y = stage.person().middle("iframe[title='Other site']")
    stage.person().click(x + 100, y + 35)
    taken(stage)


def test_what_the_machine_does_itself_never_counts_as_the_person(stage):
    """Presses, keys, words, the wheel and new pages, over and over, with the mark they carry as the only
    difference."""
    stage.open("/")
    for round_ in range(1, 4):
        text = stage.look()
        stage.hand("click", ref=stage.ref("Generate token", text))
        stage.hand("click", ref=stage.ref("In the shadow", text))
        line = [ln for ln in text.splitlines() if "Frame button" in ln][1]
        stage.hand("click", ref=line.split("[")[1].split("]")[0])
        stage.hand("type", ref=stage.ref("Full box", text), text=f"round {round_}")
        for key in ("Home", "Shift+Tab", "ArrowDown", "Escape"):
            stage.hand("key", key=key)
        stage.hand("scroll", to="down")
        assert stage.js("out.textContent") == "made 1", round_
        assert stage.hand("click", ref=stage.ref("or read more", text))["page"]["title"] == "Page two"
        stage.hand("open", url=stage.site.base + "/")
        state = stage.state()
        assert (state["holder"], state["did"]) == ("machine", []), round_


def test_a_glide_and_the_words_after_it_are_the_machines_own_too(make):
    stage = make()
    stage.open("/", still=False)
    text = stage.look()
    for _ in range(3):
        stage.hand("click", ref=stage.ref("Generate token", text))
        stage.hand("type", ref=stage.ref("Token name", text), text="some words")
    stage.hand("scroll", to="bottom")
    assert stage.js("out.textContent") == "made 3" and stage.state()["holder"] == "machine"


def test_with_a_compositor_only_a_mouse_that_moved_is_the_person(make, monkeypatch):
    """A page that slides under a resting mouse makes moves of its own. The compositor knows where the mouse
    is."""
    monkeypatch.setattr(hands, "GRACE_S", 0.0)
    at, asked = [100, 100], []

    def cursor():
        asked.append(1)
        return tuple(at)
    stage = make(cursor=cursor)
    stage.open("/slides")
    p = stage.person()
    p.move(200, 200)
    p.move(400, 420)
    time.sleep(0.4)
    assert stage.state()["holder"] == "machine"
    stage.hand("click", ref=stage.ref("Move everything"))
    assert stage.state()["holder"] == "machine"
    quiet = len(asked)
    time.sleep(0.6)
    assert len(asked) == quiet              # nothing moves, so nobody asks
    at[0] += 7
    p.move(420, 430)
    time.sleep(0.3)
    assert stage.state()["holder"] == "machine"
    at[1] += 8
    p.move(440, 450)
    taken(stage)


def test_a_mouse_already_moving_when_the_panel_comes_does_not_take_it(make, monkeypatch):
    monkeypatch.setattr(hands, "GRACE_S", 0.8)
    at = [100, 100]
    stage = make(cursor=lambda: tuple(at))
    stage.open("/three")
    stage.runner.call(lambda: stage.service.hands.hand._panel_moved())
    p = stage.person()
    for i in range(6):
        at[0] += 40
        p.move(300 + 10 * i, 300)
    assert stage.state()["holder"] == "machine"
    time.sleep(1.2)
    assert stage.state()["holder"] == "machine"         # where it came to rest is where it starts from
    at[0] += 40
    p.move(500, 300)
    taken(stage)


def test_the_person_going_to_another_page_or_tab_has_it(stage):
    stage.open("/three")
    time.sleep(hands.GRACE_S)
    stage.runner.call(lambda: setattr(stage.service.hands.hand, "_acted", -1e9))
    stage.person().call("Page.navigate", url=stage.site.base + "/two?q=what+they+typed#here")
    state = taken(stage, timeout=3)
    until(lambda: stage.state()["did"] and stage.state()["did"][0]["title"], 4, "the title of the page")
    assert stage.state()["did"] == [{"kind": "page", "url": stage.site.base + "/two",
                                     "title": "Page two"}], state
    stage.open("/three")
    other = stage.proc.devtools.new_tab(stage.site.base + "/two")
    stage.proc.devtools.activate(other["id"])
    taken(stage, timeout=3)


def test_the_panel_put_away_and_the_tab_closed_are_the_persons_doing(stage):
    stage.open("/three")
    stage.panel.on_screen = False
    e = stage.refused("look")
    assert (e.code, str(e)) == ("hidden", "The browser panel was put away.")
    taken(stage, "hidden")
    stage.panel.on_screen = True
    stage.open("/send")
    stage.hand("click", ref=stage.ref("Send"))
    stage.proc.devtools.close(stage.tab)
    state = taken(stage, "closed", timeout=3)
    assert state["wants"] is None and state["page"] is None
    assert stage.refused("look").code == "taken"


def test_a_tab_closed_in_the_middle_of_an_act_ends_the_act(stage):
    stage.open("/", still=False)
    ref, tab = stage.ref("Generate token"), stage.tab
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    stage.proc.devtools.close(tab)
    with pytest.raises(browserd.BrowserdError) as e:
        going.result(5)
    assert (e.value.code, str(e.value)) == ("no_tab", "That page is gone.")
    taken(stage, "closed")


def test_the_machine_can_hand_it_over_itself(stage):
    stage.open("/three")
    seen = stage.state()["seq"]
    got = stage.hand("over", why="puzzle")
    assert (got["holder"], got["why"]) == ("person", "puzzle") and got["seq"] > seen
    assert stage.refused("over", why="asked").code == "taken"


# -- what the person did --

def test_what_they_did_is_pages_and_names_and_never_what_they_typed(stage):
    stage.open("/")
    stage.hand("over", why="signin")
    p = stage.person()
    p.press("#name")
    for c in "sesame":
        p.key(c, "", 0, c)
    p.press("#area")
    p.press("#rich")
    p.press("h1")
    p.press("#gen")
    p.press("a")
    until(lambda: stage.js("document.title") == "Page two", 5, "the page they went to")
    until(lambda: any(d.get("title") == "Page two" for d in stage.state()["did"]), 4, "its title")
    did = stage.state()["did"]
    assert did == [{"kind": "click", "name": "Token name"}, {"kind": "click", "name": "Notes"},
                   {"kind": "click", "name": "Editor"}, {"kind": "click", "name": "Generate token"},
                   {"kind": "click", "name": "or read more"},
                   {"kind": "page", "url": stage.site.base + "/two", "title": "Page two"}]
    p.press("a")                        # and on the page after that one
    until(lambda: stage.state()["did"][-1].get("title") == "Page three", 5, "the next page")
    assert stage.state()["did"][-2] == {"kind": "click", "name": "On to three"}
    assert "sesame" not in str(stage.state()) and "old words" not in str(did) and "secret" not in str(did)


def test_only_the_last_twelve_things_are_kept(stage):
    stage.open("/three")
    stage.hand("over", why="asked")
    for _ in range(15):
        stage.person().press("button")
    until(lambda: len(stage.state()["did"]) == 12, 2, "the presses")


# -- what is drawn, and that it goes --

def test_the_frame_and_the_pointer_are_there_while_the_machine_has_the_page(stage):
    stage.open("/", still=False)
    until(lambda: stage.drawn()["frame"] == 1, 2, "the frame")
    assert stage.js(OVERLAY) == {"open": True, "events": "none"} and stage.drawn()["pointer"]["seen"] == 0
    ref = stage.ref("Generate token")
    going = stage.doing(lambda: stage.hand("click", ref=ref), when="click")
    state = stage.state()
    assert state["doing"] == {"verb": "click", "name": "Generate token", "host": "127.0.0.1"}
    until(lambda: stage.drawn()["label"] == "Click: Generate token" or going.over, 2, "the label")
    assert not going.over
    going.result()
    drawn, (x, y) = stage.drawn(), stage.person().middle("#gen")
    assert abs(drawn["pointer"]["x"] - x) < 2 and abs(drawn["pointer"]["y"] - y) < 2 and drawn["frame"] == 1
    until(lambda: stage.drawn()["label"] == "", 4, "the label to go")
    assert stage.drawn()["pointer"]["seen"] == 1 and stage.state()["doing"] is None


def test_the_rules_of_a_strict_page_do_not_stop_the_frame(stage):
    stage.open("/strict")
    until(lambda: stage.drawn()["frame"] == 1, 2, "the frame")
    x = "getComputedStyle(document.querySelector('bombadil-hands')).position"
    assert stage.js(x) == "fixed" and stage.hand("click", ref=stage.ref("Quiet"))["done"] is True


def test_the_frame_stays_while_somebody_watches_and_goes_by_itself_after(stage, monkeypatch):
    monkeypatch.setattr(handpage, "KEEP_S", 1.0)
    monkeypatch.setattr(hands, "KEEP_EVERY_S", 0.3)
    stage.open("/send")
    stage.hand("click", ref=stage.ref("Send"))
    stage.hand("over", why="asked")
    for _ in range(6):
        time.sleep(0.3)
        assert stage.state()["wants"] == "Send" and stage.drawn()["label"] == "Yours: Send"
    until(lambda: stage.js(HOSTS) == 0, 4, "the pointer to go when nobody asks")


def test_the_overlay_takes_no_click_and_a_page_cannot_see_into_it(stage):
    stage.open("/three")
    assert stage.js("document.querySelector('bombadil-hands').shadowRoot") is None
    assert stage.js("typeof __bombadil + typeof __bombadilHands") == "undefinedundefined"
    assert stage.js("document.elementFromPoint(3, 3).localName") != "bombadil-hands"
    assert stage.js("document.activeElement.localName") == "body"


def test_the_frame_lies_over_a_dialog_of_the_page_and_dims_nothing(stage):
    stage.open("/modal")
    stage.hand("click", ref=stage.ref("Open it"))
    until(lambda: stage.drawn()["frame"] == 1, 2, "the frame")
    host = "document.querySelector('bombadil-hands')"
    assert stage.js(f"getComputedStyle({host}, '::backdrop').display") == "none"
    assert stage.hand("click", ref=stage.ref("Close it"))["done"] is True and stage.js("m.open") is False
    order = stage.person().call("DOM.getTopLayerElements")["nodeIds"]
    assert order, "the overlay is in the top layer"


def test_nothing_of_ours_stays_after_the_end(stage):
    stage.open("/", still=False)
    stage.hand("click", ref=stage.ref("Generate token"))
    p, tab = stage.person(), stage.tab
    before = p.call("Page.getFrameTree")
    stage.hand("end")
    until(lambda: stage.js(HOSTS, tab) == 0, 2, "the overlay to go")
    p.call("Page.enable")
    world = p.call("Page.createIsolatedWorld", frameId=before["frameTree"]["frame"]["id"],
                   worldName="bombadil")
    left = p.call("Runtime.evaluate", contextId=world["executionContextId"], returnByValue=True,
                  expression="typeof __bombadil")["result"]["value"]
    assert left == "undefined"
    p.call("Page.navigate", url=stage.site.base + "/two")
    until(lambda: stage.js("document.title", tab) == "Page two", 5, "another page")
    assert stage.js(HOSTS, tab) == 0
    assert stage.hand("end") == {} and stage.ask("hands_end", hand="0123456789") == {}
    e = stage.refused("look")
    assert (e.code, str(e)) == ("no_hand", "Those hands are not on the browser any more.")


def test_a_page_that_waits_for_an_answer_loses_the_frame_once_it_has_one(stage):
    stage.open("/asks")
    p, tab = stage.person(), stage.tab
    p.call("Page.enable")
    stage.hand("click", ref=stage.ref("Ask me"))
    stage.hand("end")
    p.call("Page.handleJavaScriptDialog", accept=False)
    until(lambda: stage.js(HOSTS, tab) == 0, 2, "the frame to go")
    assert stage.js("document.title", tab) == "said false"


def test_a_page_kept_for_the_back_button_comes_back_without_the_frame(stage):
    stage.open("/two")
    stage.hand("click", ref=stage.ref("On to three"))
    stage.hand("over", why="asked")
    until(lambda: stage.js(HOSTS) == 0, 2, "the frame to go")
    stage.js("history.back()")
    until(lambda: stage.js("document.title") == "Page two", 5, "the page before")
    assert stage.js(HOSTS) == 0
    until(lambda: stage.state()["did"][-1:] == [{"kind": "page", "url": stage.site.base + "/two",
                                                 "title": "Page two"}],
          4, "where they went")
    stage.person().press("h1 + a")
    until(lambda: {"kind": "click", "name": "On to three"} in stage.state()["did"], 2,
          "a press on the page that came back")


def test_new_hands_take_the_place_of_the_old_ones(stage):
    stage.open("/two")
    first = stage.tab
    stage.ask("hands_begin", hand="0123456789abcdef", still=True)
    until(lambda: stage.js(HOSTS, first) == 0, 2, "the first hands to go")
    assert stage.refused("look").code == "no_hand"
    assert stage.ask("hands_look", hand="0123456789abcdef")["done"] is True


def test_hands_nobody_asks_about_let_go_by_themselves(stage, monkeypatch):
    monkeypatch.setattr(hands, "LEASE_S", 0.8)
    stage.open("/two")
    tab = stage.tab
    for _ in range(4):
        time.sleep(0.4)
        assert stage.state()["holder"] == "machine"         # asked about, so they stay
    until(lambda: stage.js(HOSTS, tab) == 0, 4, "the frame to go")
    assert stage.refused("look").code == "no_hand"


def test_a_page_the_person_had_too_long_is_let_go(stage, monkeypatch):
    monkeypatch.setattr(hands, "WHEEL_S", 0.6)
    stage.open("/two")
    stage.hand("over", why="asked")
    until(lambda: stage.refused_or_state() == "no_hand", 4, "the hands to end")


def test_the_frame_goes_when_the_service_stops(stage):
    stage.open("/two")
    p, tab = stage.person(), stage.tab
    stage.runner.stop()
    assert p.evaluate(HOSTS) == 0, tab


# -- whose tab it is --

def test_this_page_is_the_tab_in_front_and_is_never_taken_elsewhere(stage):
    theirs = stage.proc.devtools.new_tab(stage.site.base + "/two")
    stage.proc.devtools.activate(theirs["id"])
    until(lambda: stage.js("document.title", theirs["id"]) == "Page two", 5, "their page")
    stage.begin()
    got = stage.hand("look")
    assert got["own"] is False and got["page"]["title"] == "Page two" and stage.tab == theirs["id"]
    assert stage.panel.showed == 1
    got = stage.hand("open", url=stage.site.base + "/three")
    assert got["own"] is True and stage.tab != theirs["id"]
    assert stage.js("document.title + location.search", theirs["id"]) == "Page two"
    assert stage.js(HOSTS, theirs["id"]) == 0


def test_a_call_in_a_window_of_its_own_is_never_this_page(another, make, request):
    site = chromium.Pages(render([""]))
    request.addfinalizer(site.stop)
    stage = make(another(app=site.base + "/two"))        # as calls.py opens one
    call = until(lambda: stage.proc.devtools.tabs(), 5, "the call")[0]["id"]
    until(lambda: stage.js("document.title", call) == "Page two", 5, "its page")
    stage.begin()
    assert stage.refused("look").code == "no_tab"        # there is no page in the panel
    theirs = stage.proc.devtools.new_tab(site.base + "/three")["id"]
    stage.proc.devtools.activate(theirs)
    until(lambda: stage.js("document.readyState", theirs) == "complete", 5, "their page")
    stage.proc.devtools.activate(call)                   # they were in the call last
    assert stage.js("document.visibilityState", call) == "visible"
    got = stage.hand("look")
    assert got["own"] is False and stage.tab == theirs and stage.js(HOSTS, call) == 0


class Windows:
    """Hyprland as the hands ask it: which windows there are, and which of them fills the screen."""
    available = True

    def __init__(self, *full, large=""):
        self.full, self.large = full, large

    def clients(self):
        return [{"class": c, "fullscreen": 2 if c in self.full else int(c == self.large)}
                for c in (browser.CLASS, "chrome-call-Default")]

    def request(self, *_a):
        raise OSError("it says nothing of the mouse")


def fill_the_screen(stage, tab) -> None:
    who = stage.person(tab)
    window = who.call("Browser.getWindowForTarget", targetId=tab)["windowId"]
    who.call("Browser.setWindowBounds", windowId=window, bounds={"windowState": "fullscreen"})
    until(lambda: stage.js("matchMedia('(display-mode: fullscreen)').matches", tab), 5, "the full screen")


@pytest.mark.parametrize("hyprland", [None, Windows("chrome-call-Default"), Windows(browser.CLASS, "chrome-call-Default"),
                                      Windows(large=browser.CLASS)],
                         ids=["nobody to ask", "asked", "a film in the panel too", "the panel as large as the desk"])
def test_a_call_that_fills_the_screen_is_never_this_page(another, make, request, hyprland):
    site = chromium.Pages(render([""]))
    request.addfinalizer(site.stop)
    stage = make(another(app=site.base + "/two"))
    stage.panel.hypr = hyprland or stage.panel.hypr
    call = until(lambda: stage.proc.devtools.tabs(), 5, "the call")[0]["id"]
    until(lambda: stage.js("document.title", call) == "Page two", 5, "its page")
    fill_the_screen(stage, call)
    assert stage.js("matchMedia('(display-mode: standalone)').matches", call) is False     # it no longer says so
    stage.begin()
    assert stage.refused("look").code == "no_tab"
    theirs = stage.proc.devtools.new_tab(site.base + "/three")["id"]
    until(lambda: stage.js("document.readyState", theirs) == "complete", 5, "their page")
    stage.proc.devtools.activate(call)
    stage.hand("look")
    assert stage.tab == theirs and stage.js(HOSTS, call) == 0


def test_a_page_of_the_panel_that_fills_the_screen_is_still_this_page(another, make):
    stage = make(another())
    stage.panel.hypr = Windows(browser.CLASS)
    film = stage.proc.devtools.new_tab(stage.site.base + "/two")["id"]
    until(lambda: stage.js("document.title", film) == "Page two", 5, "the film")
    fill_the_screen(stage, film)
    stage.begin()
    stage.hand("look")
    assert stage.tab == film


def test_a_call_that_is_still_loading_is_not_taken_for_this_page(another, make, request):
    site = chromium.Pages(render([""]))
    request.addfinalizer(site.stop)
    stage = make(another(app=site.base + "/two"))
    call = until(lambda: stage.proc.devtools.tabs(), 5, "the call")[0]["id"]
    until(lambda: stage.js("document.title", call) == "Page two", 5, "its page")
    busy = "setTimeout(function () { var end = Date.now() + 2300; while (Date.now() < end); }, 50)"
    stage.begin()
    stage.js(busy, call)
    time.sleep(0.2)
    assert stage.refused("look").code == "no_tab"
    theirs = stage.proc.devtools.new_tab(site.base + "/three")["id"]
    until(lambda: stage.js("document.readyState", theirs) == "complete", 5, "their page")
    stage.proc.devtools.activate(call)
    stage.js(busy, call)
    time.sleep(0.2)
    stage.hand("look")
    assert stage.tab == theirs and stage.js(HOSTS, call) == 0


@pytest.mark.parametrize("address", ["https://teams.microsoft.com/dl/launcher/launcher.html?type=meet",
                                     "https://zoom.us/profile/setting"], ids=["a call", "a page of the same service"])
def test_a_page_of_a_calls_service_that_never_says_where_it_is_is_not_guessed_at(stage, monkeypatch, address):
    """Its page can be busy, or show a message, for longer than anybody waits. The hands neither go into what may be a
    call nor on to a page the person is not looking at."""
    hands_, places = stage.service.hands, {}
    call = [stage.proc.devtools.new_tab(f"{stage.site.base}/{n}")["id"] for n in ("three", "two")][1]
    until(lambda: stage.js("document.title", call) == "Page two", 5, "its page")
    real, tabs = hands_.place, hands_.tabs

    async def place(tab, patience=1.5):
        places.setdefault(tab["id"], []).append(patience)
        return "unknown" if tab["id"] == call else await real(tab, patience)

    async def named():
        return [{**t, "url": address} if t["id"] == call else t for t in await tabs()]
    monkeypatch.setattr(hands_, "place", place)
    monkeypatch.setattr(hands_, "tabs", named)
    stage.begin()
    no = stage.refused("look")
    assert (no.code, str(no)) == ("page", hands.SPEAKS) and places[call] == [1.5, hands.SLOW_S]


def test_a_page_that_is_slow_to_say_where_it_is_is_this_page_all_the_same(stage):
    stage.proc.devtools.new_tab(stage.site.base + "/three")
    slow = stage.proc.devtools.new_tab(stage.site.base + "/two")["id"]
    until(lambda: stage.js("document.title", slow) == "Page two", 5, "the slow page")
    stage.begin()
    stage.js("setTimeout(function () { var end = Date.now() + 2300; while (Date.now() < end); }, 50)", slow)
    time.sleep(0.2)
    stage.hand("look")
    assert stage.tab == slow


def test_the_page_slack_is_being_connected_in_is_left_alone(stage):
    slack = stage.ask("open", url=stage.site.base + "/two")["tab"]["id"]
    stage.begin()
    e = stage.refused("look")
    assert e.code == "refused" and "being connected" in str(e)
    stage.hand("open", url=stage.site.base + "/three")
    stage.hand("click", ref=stage.ref("Quiet"))
    assert stage.runner.call(lambda: stage.service.current) == slack and stage.tab != slack
    assert stage.js(HOSTS, slack) == 0
    assert "Page two" in stage.ask("read")["text"]          # the reading half still reads its own page
    stage.hand("end")
    assert stage.runner.call(lambda: stage.service.current) == slack


# -- a finer screen --

def test_the_marks_hold_on_a_screen_with_a_fraction_of_a_pixel(another, make):
    stage = make(another(scale=1.5))
    stage.open("/", still=False)
    text = stage.look()
    stage.hand("click", ref=stage.ref("Generate token", text))
    stage.hand("type", ref=stage.ref("Token name", text), text="on a fine screen")
    stage.hand("scroll", to="down")
    stage.hand("scroll", to="up")
    stage.hand("key", key="Tab")
    assert stage.js("devicePixelRatio") == 1.5 and stage.js("out.textContent") == "made 1"
    assert stage.state()["holder"] == "machine"
    stage.person().wheel(300, 300, 120)
    taken(stage)


def test_the_mark_is_new_for_every_hand_and_small(stage):
    marks = set()
    for _ in range(3):
        stage.begin()
        marks.add(stage.runner.call(lambda: stage.service.hands.hand.mark))
    assert len(marks) == 3 and all(0 < m < 0.02 for m in marks) and handtab.FAR_S > 1e6
