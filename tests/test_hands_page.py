"""What the browser hands read off a page and where their input goes, on pages like the ones people use: a table
of grades, a chat, a mail with its editor in a frame, a checkout whose boxes are badly marked, a list that keeps
its rows and fills them anew. Against a real headless Chromium, as test_hands_chromium.py is; skips when there
is none.

Everything on the pages is made up. "localhost" is another site to Chromium than "127.0.0.1", so a frame from
there is a process of its own. """

import time

import pytest
from browserd_fakes import chromium
from browserd_fakes.hands_stage import Stage
from browserd_fakes.stage import until

from bombadil import paths
from bombadil.browserd import hands, handtab, leaving, look

GRADES = """<title>Grades: Biology 1</title><h1>Biology 1</h1><table>
<caption>Grades, 5 assignments, 100 points</caption>
<tr><th>Name<th>Due<th>Score<th>Out of<th>Status
<tr><th><a href="/report">Lab report 1</a><td>3 Mar<td>8<td>10<td>
<tr><th><a href="/essay">Essay</a><td>10 Mar<td><td>100<td>Missing
<tr><th><a href="/quiz">Quiz 5</a><td>12 Mar<td>5<td>5<td><img src="/tick.png" width=10 height=10>
<tr><td><td><td><td><td></table><button>Submit assignment</button>"""

WEEK = """<title>Timetable</title><table><caption>Week 3, 5 lessons</caption>
<tr><th><th>Mon<th>Tue<th>Wed<tr><th>9:00<td rowspan=2>Lab, room 5<td>Maths<td>
<tr><th>10:00<td><td>Art<tr><th>11:00<td colspan=3>Assembly<tr><th>12:00<td><td><td>Chess</table>
<table><tr><th>Notes<td><ul aria-label="To bring"><li>Goggles<li>Paper</ul></table>
<table><tr><td>Rent<td>500<td>paid<tr><td>Food<td><td>due<tr><td colspan=3><h2>Next week</h2><p>Nothing</table>"""

CHAT = """<title>Study group</title><body style="font:14px sans-serif"><div role=log>
<div style="display:flex"><img alt="" width=30 height=30><div><div><b>Sam Lee</b> <span>10:21</span></div>
<div>Can you send me the <i>40</i> pounds?</div><div>Before 12 please</div></div></div>
<div style="display:flex"><img alt="" width=30 height=30><div><div><b>Kim Park</b> <span>10:22</span></div>
<div>No, it was 14<br>I looked</div><div style="white-space:pre-wrap">See:
  12 and 2</div></div></div></div>
<div style="display:flex"><span>Rent</span><span>500</span></div>
<section aria-label="Accounts 2027, total 1,234.50"><div>Savings <b>0</b></div><div>Loan <b>50</b></div></section>
<button>15 messages <span>5</span></button><label><div>Your name</div><div>(as in class)</div><input></label>
<div contenteditable role=textbox aria-label="Write to Study group">See you</div>"""

CARD = """<title>Checkout</title><h1>Pay</h1><div id=drawn>no card yet</div>
<div><label for=a>Card number</label><input id=a oninput="drawn.textContent = value.replace(/(....)/g, '$1 ')"></div>
<div><label for=b>Expiry</label><input id=b placeholder="MM / YY"></div>
<div><span id=l>Security code</span><input id=c aria-labelledby=l></div>
<div>Postcode <input id=d placeholder=Postcode></div>
<div role=grid><div role=row><div role=gridcell>IBAN <input id=e name=iban aria-label="Pay from"></div></div></div>"""

CODE = """<title>Check</title><h1>One more step</h1><div>We sent 6 digits to your phone.</div>
<input id=a aria-label="Verification code"><div>""" + "<input maxlength=1 class=one>" * 6 + "</div>"

SIGNIN = """<title>Sign in</title><label>Password <input type=password id=a></label>
<button onclick="a.type = 'text'">Show password</button>"""

EDITOR = "<html><body contenteditable aria-label=Message><p><br></p></body></html>"
DESIGN = "<html><body aria-label=Message><p><br></p><script>document.designMode = 'on'</script></body></html>"
COMPOSE = """<title>New mail</title><label>Subject <input id=s></label>
<iframe id=ed title="Rich text area" style="width:400px;height:120px" {frame}></iframe><button>Attach</button>"""

# Six rows for two hundred things, as a list that only draws what is seen keeps them.
FEED = """<title>Feed</title><div id=v></div>
<button id=like onclick="document.title = 'liked'">Rated 12</button>
<button id=later onclick="document.title = 'again'">New try in 28 s</button>
<script>var first = 0;
for (var k = 0; k < 6; k++) v.insertAdjacentHTML('beforeend', '<div><button></button></div>');
function draw(name) { [].forEach.call(v.querySelectorAll('button'), function (b, k) {
  b.textContent = name + ' ' + (first + k); b.onclick = function () { document.title = b.textContent; }; }); }
draw('Archive item');</script>"""

FILES = """<title>Files</title><ul><li><button id=b onclick="document.title = 'gone ' + this.textContent">
Remove draft to alex</button></ul><table><tr><td>Ann<td><input id=g aria-label="Grade for Ann"><tr><td>Bob<td>
<select id=p aria-label="Group of Bob"><option>One<option>Two</select></table>
<label for=t style="padding:4px">Keep the plan</label>
<input type=checkbox id=t style="position:absolute;opacity:0;width:0;height:0">"""

# A mail opens with a press on its row; the row's own buttons do something else.
INBOX = """<title>Inbox</title><style>td { padding: 4px 30px }</style><table>
<tr onclick="document.title = 'open 1'"><td><input type=checkbox aria-label=Select onclick="event.stopPropagation()">
<td>Sam Lee<td>Trip on Friday<td>10:21
<tr onclick="document.title = 'open 2'"><td>Rail Shop<td><button onclick="event.stopPropagation();
document.title = 'removed'" style="width:100%">Remove</button><td>Your ticket</table>
<div onclick="document.title = 'bare'">Only words</div>"""

# What can be done with a card or a file comes up over it when the mouse is there.
CARDS = """<title>Shop</title><style>.x { display: none } div:hover > .x { display: inline }
div:hover > .y { visibility: hidden }</style>
<div id=c onclick="document.title = 'jacket'" style="width:400px;height:90px">Blue jacket <b>&pound;48</b>
<button class=x onclick="event.stopPropagation(); document.title = 'added'" style="width:200px;height:80px">Quick
add</button></div><div onclick="document.title = 'plan'" style="width:400px">Plan for the garden
<span class=y>3 March</span></div>"""


def component(css: str = "", inside: str = "", after: str = "") -> str:
    """A web component's button: the words are the page's, the button is in a closed shadow root."""
    return """<title>Tokens</title><style>body { font: 14px/20px sans-serif }</style><my-form>Make one</my-form>
<my-btn id=h>Generate token</my-btn>""" + after + """<script>function make(tag, html) {
customElements.define(tag, class extends HTMLElement { constructor() { super();
  var r = this.attachShadow({mode: 'closed'}); r.innerHTML = html;
  var b = r.querySelector('button'); if (b) b.onclick = function () { document.title = 'PRESSED'; }; } }); }
make('my-btn', '<style>button { font: inherit; border: 0; """ + css + """ }</style><button><slot></slot></button>""" \
        + inside + """'); make('my-form', '<my-btn><slot></slot></my-btn>');</script>"""


PAGES = {
    "/grades": GRADES, "/week": WEEK, "/chat": CHAT, "/card": CARD, "/code": CODE, "/signin": SIGNIN,
    "/same": COMPOSE.replace("{frame}", f'srcdoc="{EDITOR}"'),
    "/other": COMPOSE.replace("{frame}", 'src="{other}/editor"'), "/editor": EDITOR,
    "/design": COMPOSE.replace("{frame}", f'srcdoc="{DESIGN}"'),
    "/feed": FEED, "/files": FILES, "/inbox": INBOX, "/cards": CARDS,
    "/tall": component("padding: 10px 16px"), "/low": component("padding: 4px 10px"), "/lowest": component("padding: 0"),
    "/lid": component("padding: 4px 10px", after="<div style='position:fixed;inset:0'></div>"),
    "/lidin": component("padding: 4px 10px", inside="<div style=\"position:fixed;inset:0\"></div>"),
    "/map": """<title>Map</title><svg width=300 height=60><a href="/two"><rect width=100 height=40 fill=red />
<text y=20>Kingston</text></a></svg>""",
    "/two": "<title>Page two</title>",
    "/zoom": """<title>Zoom</title><body style="margin:0"><div style="height:380px"></div>
<div style="margin-left:620px"><button id=send onclick="document.title = 'SENT'">Send</button>
<button id=draft onclick="this.textContent = 'Saved'">Save draft</button></div>
<iframe id=f style="position:absolute;left:560px;top:460px;width:200px;height:80px;border:0"
srcdoc="<button onclick='this.textContent=`Kept`'>Keep it</button>"></iframe>""",
    "/lone": "<title>Lone</title><input id=i aria-label=Colour>",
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


@pytest.fixture
def stage(home, proc, monkeypatch):
    monkeypatch.setattr(hands, "STILL_DWELL_S", 0.05)
    other = [""]

    def page(path, query):
        if path not in PAGES:
            return 404, "<title>None</title>nothing"
        return 200, "<!doctype html><html lang=en>" + PAGES[path].replace("{other}", other[0])
    made = Stage(proc, page, guard=leaving.load(paths.leaving_table()))
    other[0] = made.other
    yield made
    made.close()


def rows(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines()]


def box(stage, name: str = "Message") -> str:
    """The ref of an editor in a frame, once it is there."""
    return until(lambda: next((line.split("[")[1].split("]")[0] for line in stage.look().splitlines()
                               if f'textbox "{name}"' in line), None), 5, "the editor")


# -- what a look says --

def test_a_table_is_read_a_row_at_a_time_and_loses_no_cell(stage):
    stage.open("/grades")
    text = stage.look()
    assert rows(text)[1:] == [
        'table "Grades, 5 assignments, 100 points"',
        'row: "Name" | "Due" | "Score" | "Out of" | "Status"',
        'row: [e1] link "Lab report 1" | "3 Mar" | "8" | "10" | (empty)',
        'row: [e2] link "Essay" | "10 Mar" | (empty) | "100" | "Missing"',
        'row: [e3] link "Quiz 5" | "12 Mar" | "5" | "5" | (picture)',
        '[e4] button "Submit assignment"']
    # what is asked for comes with its whole row, and with what it is in
    assert rows(stage.look("missing")) == [
        'table "Grades, 5 assignments, 100 points"',
        'row: [e2] link "Essay" | "10 Mar" | (empty) | "100" | "Missing"']


def test_a_cell_over_more_rows_or_columns_does_not_move_the_ones_after_it(stage):
    stage.open("/week")
    assert rows(stage.look()) == [
        'table "Week 3, 5 lessons"', 'row: (empty) | "Mon" | "Tue" | "Wed"',
        'row: "9:00" | "Lab, room 5" | "Maths" | (empty)', 'row: "10:00" | (as above) | (empty) | "Art"',
        'row: "11:00" | "Assembly" (over 3 columns)', 'row: "12:00" | (2 empty) | "Chess"',
        # (a list in a cell does not go on one line)
        "row", '"Notes"', 'list "To bring"', '"Goggles"', '"Paper"',
        # and one that Chromium takes for a page laid out in a table
        'row: "Rent" | "500" | "paid"', 'row: "Food" | (empty) | "due"', 'heading 2 "Next week"', '"Nothing"']


def test_words_that_are_apart_on_the_page_are_apart_in_a_look(stage):
    stage.open("/chat")
    lines = rows(stage.look())
    assert lines[:6] == ['"Sam Lee 10:21"', '"Can you send me the 40 pounds?"', '"Before 12 please"',
                         '"Kim Park 10:22"', '"No, it was 14"', '"I looked"']
    assert lines[6:] == [
        '"See:"', '"12 and 2"',
        '"Rent" | "500"',           # beside each other
        'region "Accounts 2027, total 1,234.50"', '"Savings 0"', '"Loan 50"',
        '[e1] button "15 messages 5"',
        '[e2] textbox "Your name (as in class)"',       # its label, in two blocks, is its name
        "[e3] textbox \"Write to Study group\" holding 'See you'"]
    assert rows(stage.look("14")) == ['"Kim Park 10:22"', '"No, it was 14"', '"I looked"']     # and who said it


def test_only_what_a_name_has_said_is_left_out():
    assert not look._apart("Send", "Send now") and look._apart("Later", "Send now")
    assert look._apart("5", "15 messages") and look._apart("5", "Total 1.5") and look._apart("5", "5,000")
    assert not look._apart("5", "Quiz 5") and not look._apart("5", "15 of 5") and not look._apart("12.5", "At 12.5.")


# -- what is nobody's to read --

def test_a_card_a_code_and_a_password_the_person_typed_are_in_no_later_look(stage):
    """None of these boxes is marked as what it is: the guard knows them by their names."""
    typed = {"/card": {"#a": "4111111111111111", "#b": "12 / 29", "#c": "737", "#d": "AB1 2CD",
                       "#e": "GB00TEST12345678901234"},
             "/code": {"#a": "918273", ".one": "Z"}, "/signin": {"#a": "hunter22"}}
    for path, values in typed.items():
        stage.open(path)
        p = stage.person()
        for selector, value in values.items():
            p.press(selector)
            p.call("Input.insertText", text=value)
        if path == "/signin":
            p.press("button")               # "Show password", before the machine ever saw the box
            assert stage.js("a.type") == "text"
        until(lambda: stage.state()["holder"] == "person", 2, "the person to have it")
        stage.begin()                       # and in the next turn new hands look at "this page"
        text = stage.look()
        assert stage.js("location.pathname") == path
        for selector, value in values.items():
            if selector == "#d":
                assert "\"Postcode\" holding 'AB1 2CD'" in text
                continue
            assert value not in text and "4111" not in text, text
        said = {"/card": ['textbox "Card number"', 'textbox "Expiry"', 'textbox "Security code"', 'textbox "Pay from"'],
                "/code": ['textbox "Verification code"', "textbox"], "/signin": ['textbox "Password"']}[path]
        for name in said:
            assert f"{name} (filled in, not shown)" in text, text
        assert stage.js("document.querySelector('#a').value") == values["#a"]
        # nor where the page draws a card with the number on it
        assert ('"(not shown)"' in text) is (path == "/card")


@pytest.mark.parametrize("name, kind", [
    ("Card number", ""), ("CVV", ""), ("Expiry date (MM/YY)", ""), ("Verification code", ""), ("Password", ""),
    ("Kartennummer", ""), ("Prüfnummer", ""), ("Bestätigungscode", ""), ("Passwort", ""),
    ("Numéro de carte", ""), ("Code de vérification", ""), ("Mot de passe", ""), ("Número de tarjeta", ""),
    ("Código de seguridad", ""), ("Contraseña", ""), ("Numero di carta", ""), ("Kaartnummer", ""),
    ("Lösenord", ""), ("Numer karty", ""), ("Номер карты", ""), ("Пароль", ""), ("カード番号", ""), ("验证码", ""),
    ("비밀번호", ""), ("Number", "name=cardnumber"), ("Six digits", "id=otp-code"), ("Secret", "autocomplete=cc-csc"),
    ("Short", "placeholder=CVC")])
def test_the_guard_says_which_boxes_those_are_in_every_language_it_knows(name, kind):
    table = leaving.load(paths.leaving_table())
    attributes = dict([kind.split("=")]) if kind else {}
    assert written(table, name, attributes) == f'[e1] textbox "{name}" (filled in, not shown)'


@pytest.mark.parametrize("name", ["First name", "Postcode", "Course code", "Discount code", "Number of guests",
                                  "Subject", "Code review notes"])
def test_every_other_box_is_read(name):
    assert written(leaving.load(paths.leaving_table()), name, {}) == f"[e1] textbox \"{name}\" holding 'words'"


def written(table, name: str, attributes: dict) -> str:
    """The line of a box in a look, as the hands ask for one."""
    nodes = [{"nodeId": "1", "role": {"value": "textbox"}, "name": {"value": name}, "value": {"value": "words"},
              "backendDOMNodeId": 1}]
    hand = hands.Hand.__new__(hands.Hand)
    hand.guard, hand.typed, hand.tab = table, False, type("Tab", (), {"url": "https://shop.example.com/x"})()
    at = look.Look(None, look.Refs(), hand._is_secret)
    at._write(look._Frame(None, "main", nodes, attributes={1: {"tag": "input", "type": "text", **attributes}}),
              0, None, 0.0)
    return look.write(at.lines, 800)


def test_a_guard_that_breaks_lets_no_value_through(stage):
    class Guard:
        def typing(self, target):
            raise ValueError("a broken table")
    stage.service.hands.guard = Guard()
    stage.open("/lone")
    stage.js("i.value = 'green'")
    assert 'textbox "Colour" (filled in, not shown)' in stage.look()


# -- the box that has the keyboard --

@pytest.mark.parametrize("path", ["/same", "/other", "/design"])
@pytest.mark.parametrize("first", [False, True], ids=["alone", "after the subject"])
def test_the_words_for_an_editor_in_a_frame_go_into_it(stage, path, first):
    stage.open(path)
    ref = box(stage)
    if first:
        stage.hand("type", ref=stage.ref("Subject"), text="Week 3")
    got = stage.hand("type", ref=ref, text="When is the lab open?")
    assert got["done"] is True and "not_changed" not in got["happened"]
    assert stage.js("s.value") == ("Week 3" if first else "")
    assert "holding 'When is the lab open?'" in next(line for line in rows(stage.look()) if '"Message"' in line)
    stage.hand("type", ref=ref, text=" Thanks", add=True)
    assert "holding 'When is the lab open? Thanks'" in stage.look() and stage.js("s.value") in ("Week 3", "")


def test_a_page_that_moves_the_keyboard_away_from_an_editor_stops_the_typing(stage):
    stage.open("/same", still=False)
    ref = box(stage)
    stage.js("ed.contentDocument.body.oninput = function () { "
             "if (this.innerText.length > 5) document.getElementById('s').focus(); }")
    e = stage.refused("type", ref=ref, text="When is the lab open?")
    assert (e.code, str(e)) == ("page", "The page went on to something else while it was typed in. Look again.")
    assert stage.js("s.value") == ""


# -- a thing that is something else now --

OTHER = ("stale", "That is something else now. Look again.")


def refused(stage, op, **args) -> tuple[str, str]:
    e = stage.refused(op, **args)
    return e.code, str(e)


def test_a_row_filled_anew_since_the_look_is_not_pressed(stage):
    stage.open("/feed")
    ref = stage.ref("Archive item 0")
    stage.js("first = 3; draw('Archive item')")         # the list scrolled: the same button, another item
    assert refused(stage, "click", ref=ref) == OTHER
    assert stage.js("document.title") == "Feed" and stage.state()["holder"] == "machine"
    assert stage.ref("Archive item 3") == ref           # the new look has its name now
    assert stage.hand("click", ref=ref)["page"]["title"] == "Archive item 3"
    stage.open("/files")
    text = stage.look()
    stage.js("b.textContent = 'Remove draft to kim'; g.setAttribute('aria-label', 'Grade for Cem');"
             "p.setAttribute('aria-label', 'Group of Dan')")
    assert refused(stage, "click", ref=stage.ref("Remove draft to alex", text)) == OTHER
    assert refused(stage, "type", ref=stage.ref("Grade for Ann", text), text="7") == OTHER
    assert refused(stage, "type", ref=stage.ref("Group of Bob", text), text="Two") == OTHER
    assert stage.js("document.title + g.value + p.value") == "FilesOne"


def test_a_name_means_what_the_model_was_shown(stage):
    """A look for some words reads the whole page: what it did not show still means what the look before it
    said."""
    stage.open("/feed")
    ref = stage.ref("Archive item 0")
    stage.js("first = 3; draw('Archive item')")
    assert "Archive" not in stage.look("rated")
    assert refused(stage, "click", ref=ref) == OTHER
    assert "Archive item 3" in stage.look("archive item 3")
    assert stage.hand("click", ref=ref)["page"]["title"] == "Archive item 3"


def test_a_name_left_out_of_a_long_look_means_what_it_did():
    refs = look.Refs()
    for turn in ("first", "second"):
        lines = [look.Line(0, f'[e{i}] button "{turn} {i}"', y=i * 100.0) for i in range(1, 101)]
        for i, line in enumerate(lines, 1):
            el = handtab.El(None, "main", i, "button", f"{turn} {i}")
            assert refs.name(el) == f"e{i}"
            line.els[f"e{i}"] = el
        look.write(lines, 800, limit=1000 if turn == "second" else 100_000)
        refs.shown(lines)
    assert refs.get("e1").name == "second 1" and refs.get("e100").name == "first 100"


def test_a_number_that_goes_on_by_itself_is_the_same_thing(stage):
    stage.open("/feed")
    text = stage.look()
    stage.js("like.textContent = 'Rated 13'; later.textContent = 'New try  in 9 s'")
    assert stage.hand("click", ref=stage.ref("Rated 12", text))["page"]["title"] == "liked"
    assert stage.hand("click", ref=stage.ref("New try in 28 s", text))["page"]["title"] == "again"
    stage.open("/files")                    # in a list it is what tells one row from the next
    stage.js("b.textContent = 'Remove photo 1'")
    ref = stage.ref("Remove photo 1")
    stage.js("b.textContent = 'Remove photo 2'")
    assert refused(stage, "click", ref=ref) == OTHER and stage.js("document.title") == "Files"


@pytest.mark.parametrize("what, selector, now", [
    ("Remove draft to alex", "#b", "Remove draft to kim"), ("Keep the plan", "label", "Lose the plan")],
    ids=["a button", "a box pressed by its label"])
def test_a_thing_that_becomes_another_under_the_pointer_is_not_pressed(stage, what, selector, now):
    stage.open("/files")
    ref = stage.ref(what)
    stage.js(f"document.querySelector('{selector}').onpointermove = function () {{ this.textContent = '{now}'; }}")
    assert refused(stage, "click", ref=ref) == OTHER
    assert stage.js("document.title + t.checked") == "Filesfalse"


def test_a_row_opens_by_its_row_and_not_by_a_button_in_it(stage):
    stage.open("/inbox")
    text = stage.look()
    assert rows(text)[:3] == [
        '[e2] clickable row: [e1] checkbox "Select" (not checked) | "Sam Lee" | "Trip on Friday" | "10:21"',
        '[e4] clickable row: "Rail Shop" | [e3] button "Remove" | "Your ticket"', '[e5] clickable "Only words"']
    assert stage.look() == text
    for ref, title in (("e2", "open 1"), ("e4", "open 2"), ("e3", "removed"), ("e5", "bare")):
        assert stage.hand("click", ref=ref)["page"]["title"] == title
    assert stage.js("document.querySelector('input').checked") is False


def test_a_card_that_says_more_under_the_mouse_is_the_same_card(stage):
    stage.open("/cards")
    text = stage.look()
    assert rows(text) == ['[e1] clickable "Blue jacket £48"', '[e2] clickable "Plan for the garden 3 March"']
    assert stage.hand("click", ref="e1")["page"]["title"] == "jacket"       # and not what came up over it
    assert stage.hand("click", ref="e2")["page"]["title"] == "plan"
    stage.js("document.title = 'Shop'; c.firstChild.data = 'Red jacket '")
    assert refused(stage, "click", ref="e1") == OTHER and stage.js("document.title") == "Shop"


# -- where a press lands --

@pytest.mark.parametrize("path", ["/tall", "/low", "/lowest"])
@pytest.mark.parametrize("name", ["Generate token", "Make one"], ids=["one", "one in another"])
def test_a_web_components_button_is_pressed_however_low_it_is(stage, path, name):
    stage.open(path)
    assert stage.hand("click", ref=stage.ref(name))["page"]["title"] == "PRESSED"


@pytest.mark.parametrize("path", ["/lid", "/lidin"], ids=["on the page", "in its own shadow root"])
def test_a_lid_over_a_web_components_button_still_covers_it(stage, path):
    stage.open(path)
    assert refused(stage, "click", ref=stage.ref("Generate token")) == ("covered", hands.IS_COVERED)
    assert stage.js("document.title") == "Tokens"


def test_a_link_in_a_drawing_is_a_link(stage):
    stage.open("/map")
    assert stage.hand("click", ref=stage.ref("Kingston"))["page"]["title"] == "Page two"


def test_on_a_page_zoomed_with_two_fingers_the_pointer_is_on_the_button(stage):
    stage.open("/zoom", still=False)
    p = stage.person()
    p.call("Emulation.setPageScaleFactor", pageScaleFactor=1.8)
    until(lambda: stage.js("visualViewport.scale") > 1.7, 2, "the zoom")

    def on(b) -> bool:
        at = stage.drawn()["pointer"]
        return b[0] <= at["x"] <= b[0] + b[2] and b[1] <= at["y"] <= b[1] + b[3]
    where = "(function (r) { return [r.left, r.top, r.width, r.height]; })(%s.getBoundingClientRect())"
    assert stage.hand("click", ref=stage.ref("Save draft"))["done"] is True
    assert stage.js("draft.textContent") == "Saved"                 # the press lands where it did
    assert stage.js("visualViewport.offsetLeft + visualViewport.offsetTop") > 50
    assert on(stage.js(where % "draft"))
    stage.hand("click", ref=stage.ref("Keep it"))
    assert stage.js("f.contentDocument.querySelector('button').textContent") == "Kept"
    assert on(stage.js(where % "f"))
    assert stage.hand("click", ref=stage.ref('"Send"'))["stop"] == {"why": "leaving", "button": "Send"}
    time.sleep(0.3)
    send, drawn = stage.js(where % "send"), stage.drawn()
    assert on(send) and drawn["label"] == "Yours: Send" and abs(drawn["ring"]["x"] - send[0] + 5) < 2
    assert stage.js("document.title") == "Zoom"


def test_enter_that_changes_nothing_after_typing_is_said(stage):
    stage.open("/lone")
    got = stage.hand("type", ref=stage.ref("Colour"), text="green", enter=True)
    assert got["done"] is True and got["happened"] == ["not_changed"] and stage.js("i.value") == "green"
