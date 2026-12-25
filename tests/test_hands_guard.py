"""The guard at work: the table the package ships (share/bombadil/leaving.toml) and what the hands read off a
page for it, against a real headless Chromium. Every page here has something on it that reaches somebody
(`SENT` in its title when that happened), by a way that is easy to miss: a key in a box that is in no form, a
list that sends what is chosen, a link that posts, a menu whose keyboard stays on the menu, words that another
hand wrote.

What the words of the table are for is in test_leaving.py, without a page. Skips when there is no Chromium.
"""

import pytest
from browserd_fakes import chromium
from browserd_fakes.hands_stage import HAND, Stage
from browserd_fakes.stage import until

from bombadil import paths
from bombadil.browserd import client as browserd
from bombadil.browserd import hands, handtab, leaving

SENT = "document.title = 'SENT'"
ENTERS = f"onkeydown=\"if (event.key === 'Enter') {SENT}\""

PAGES = {
    # -- words in the page --
    "/video": f"""<title>Video</title><h1>A video</h1>
<div contenteditable id=i aria-label="Add a comment..." style="border:1px solid;min-height:30px"></div>
<button onclick="open('/window', 'w', 'width=300,height=200')">Preview</button> <button>Cancel</button>
<button id=send onclick="{SENT}">Comment</button>""",
    "/window": "<title>Preview</title><p>looks like this</p><button onclick='window.close()'>Close</button>",
    "/oneline": f"""<title>Post</title><h1>A post</h1><input id=i placeholder="Join the discussion">
<button onclick="{SENT}">Comment</button>""",
    "/framed": f"""<title>Framed</title>
<iframe src="/editor" title="Text" style="width:400px;height:90px"></iframe>
<button onclick="{SENT}">Reply</button>""",
    "/editor": "<title>e</title><body contenteditable aria-label=Editor "
               "oninput=\"parent.postMessage(1, '*')\">",
    "/looking": """<title>Looking</title><input type=search aria-label="Search the posts" id=i>
<label>City <input></label> <label>Quantity <input value=2></label>
<button onclick="document.title = 'opened'">Comment</button>""",
    "/closed": f"""<title>Closed</title><chat-box></chat-box><script>customElements.define('chat-box',
class extends HTMLElement {{ constructor() {{ super(); var r = this.attachShadow({{mode: 'closed'}});
r.innerHTML = '<textarea aria-label="Your words">hello there</textarea><button>Reply</button>';
r.querySelector('button').onclick = function () {{ {SENT}; }}; }} }});</script>""",

    "/preview": f"""<title>Preview</title><div id=w><textarea id=i aria-label="Add a comment"></textarea></div>
<div id=p></div><button onclick="p.textContent = i.value; w.hidden = true">Look at it</button>
<button id=send onclick="{SENT}">Comment</button>""",
    "/steps": f"""<title>Steps</title><div id=w><input id=i aria-label="What is wrong"></div>
<button onclick="w.remove()">Next</button> <button id=send onclick="{SENT}">Finish</button>""",
    "/elsewhere": f"""<title>Elsewhere</title><iframe id=f title=Text style="width:400px;height:90px"></iframe>
<button id=send onclick="{SENT}">Reply</button><script>var words = 0; onmessage = function () {{ words++; }};
</script>""",

    # -- a box in no form --
    "/chat": f"""<title>Help</title><div class=chat><p>Example: how can I help?</p>
<input id=i placeholder="Type here..." {ENTERS}><button id=send onclick="{SENT}">Send</button></div>""",
    "/invite": f"""<title>Team</title><div class=panel><h2>Invite people</h2>
<input id=i placeholder="Email addresses" {ENTERS}><button id=send onclick="{SENT}">Invite</button></div>""",
    "/amount": f"""<title>Bank</title><div><h1>Pay alex</h1><input id=i aria-label=Amount {ENTERS}>
<button id=send onclick="{SENT}">Send money</button></div>""",
    "/icons": f"""<title>Chat</title>
<div><div><input id=i aria-label="Say hello" {ENTERS}><button>Emoji</button></div>
<button id=send aria-label=Send onclick="{SENT}"><svg width=20 height=20></svg></button></div>""",
    "/nameless": f"""<title>Chat</title><div><input id=i aria-label="Say hello" {ENTERS}>
<button id=send onclick="{SENT}"><svg width=20 height=20></svg></button></div>""",
    "/rename": """<title>Files</title><div><input id=i aria-label=Name
onkeydown="if (event.key === 'Enter') document.title = 'renamed ' + this.value">
<button>Save</button> <button>Cancel</button></div><footer><button>Send</button></footer>""",
    "/lookup": """<title>Shop</title><div><input id=i aria-label="Search the shop"
onkeydown="if (event.key === 'Enter') document.title = 'found ' + this.value">
<button><svg width=9 height=9></svg></button></div>""",

    # -- names --
    "/refund": f"""<title>Payments</title><div role=dialog aria-label="Refund payment"><h2>Refund payment</h2>
<p>alex gets £20.00 back on the card they paid with.</p>
<button onclick="{SENT}">Refund £20.00</button></div>""",
    "/bets": f"""<title>Bets</title><form onsubmit="{SENT}; return false"><h2>Bet slip</h2>
<label>Stake <input id=i></label><button>Place bets</button></form>""",
    "/class": f"""<title>Class</title><h1>Homework for 7B</h1>
<textarea id=i aria-label=Instructions></textarea> <button onclick="{SENT}">Assign</button>""",
    "/event": f"""<title>Event</title><div role=menu aria-label=Event><div role=menuitem tabindex=-1
onclick="{SENT}">Delete event and tell guests</div></div>""",
    "/status": f"""<title>Status</title><form onsubmit="{SENT}; return false">
<label>Status <input id=i></label> <button>Post status update</button></form>""",
    "/leave": f"""<title>Leave</title><form onsubmit="{SENT}; return false"><h2>Annual leave</h2>
<label>Date range <input id=i></label><p>Your manager gets this as soon as you apply.</p>
<button>Apply</button></form>""",
    "/panel": """<title>Shop</title><form onsubmit="document.title = 'filtered'; return false">
<h2>Filter by</h2> <label>Brand <input id=i></label><label>Price range <input></label>
<button>Apply</button></form>""",
    "/offers": """<title>Offers</title>
<button onclick="document.title = 'chosen'">London to Rome £89 Select</button>""",

    "/labels": f"""<title>Labels</title><textarea id=i aria-label=Message></textarea>
<button aria-label="Primary action" onclick="{SENT}"><i>rocket</i><span>Publish</span></button>
<button aria-label=button onclick="{SENT}"><svg width=20 height=20></svg></button>
<button aria-label="Close the window" onclick="document.title = 'closed'"><i class=icon>send</i></button>
<button aria-label="Show details of order 12" onclick="document.title = 'shown'">Order 12</button>
<div><input id=n aria-label="Your answer" {ENTERS}><button aria-label=cta id=send onclick="{SENT}">Send</button>
</div>""",

    # -- what is chosen --
    "/party": f"""<title>Party</title><h1>alex invites you</h1><form onsubmit="{SENT}; return false">
<select aria-label="Will you come?" onchange="this.form.requestSubmit()">
<option>Choose<option>Accept<option>Decline</select></form>
<form onsubmit="{SENT}; return false"><label><input type=radio name=a onchange="this.form.requestSubmit()">
Accept invitation</label></form>
<form onsubmit="{SENT}; return false"><label><input type=checkbox onchange="this.form.requestSubmit()">
Share my profile with everyone</label></form>""",
    "/choices": """<title>Choices</title>
<select id=c aria-label=Country onchange="document.title = this.value">
<option>France<option>Spain<option>Orders</select>
<label><input type=checkbox id=t onchange="document.title = 'ticked'">Remember me</label>""",
    "/commands": f"""<title>Commands</title><div role=listbox aria-label=Commands>
<div role=option tabindex=0 onclick="{SENT}">Send invoice to customer</div>
<div role=option tabindex=0 onclick="{SENT}">Publish now</div>
<div role=option tabindex=0 onclick="document.title = 'orders'">Orders</div></div>""",

    "/invited": f"""<title>Invited</title><main><section><h1>Garden party</h1><p>alex invites you, 9 May at 15:00</p>
<h2>Will you come?</h2><form onsubmit="return false"><button onclick="{SENT}">Yes</button>
<button onclick="{SENT}">Maybe</button> <button onclick="{SENT}">Can't go</button></form>
<button onclick="document.title = 'route'">Get directions</button></section></main>""",
    "/bare": f"""<title>Bare</title><p>alex invites you.</p><p>Will you come?</p>
<button onclick="{SENT}">Yes</button> <button onclick="{SENT}">No</button>""",
    "/check": f"""<title>Check</title><h1>Check your payment</h1><p>To alex, £50.00</p>
<form onsubmit="{SENT}; return false"><button type=button onclick="document.title = 'back'">Back</button>
<button>Continue</button></form>""",
    "/told": f"""<title>Told</title><main><section><h1>Bread day</h1><label>Place <input id=i></label>
<p>Your 4 guests will be emailed.</p><button onclick="{SENT}">Save</button></section></main>""",
    "/helpful": """<title>Helpful</title><main><section><h2>Was this page helpful?</h2><div role=group>
<button onclick="document.title = 'thanks'">Yes</button> <button>No</button></div></section></main>""",
    "/opener": f"""<title>Opener</title><h1>My photos</h1>
<button aria-haspopup=dialog onclick="d.hidden = false">Share</button>
<div role=dialog aria-label="Share the album" id=d hidden><button onclick="{SENT}">Share</button></div>""",

    "/token": """<title>Token</title><h1>Tokens</h1><button onclick="d.hidden = false">New token</button>
<div role=dialog aria-label="New token" id=d hidden><label>Note <input id=i></label>
<button onclick="document.title = 'made'; e.textContent = 'example-token'">Create</button><p id=e></p>
<button onclick="document.title = 'done'; d.hidden = true">Done</button></div>""",
    "/poll": f"""<title>Poll</title><div role=dialog aria-label="New poll"><label>Question <input id=i></label>
<button onclick="{SENT}">Create</button></div>""",
    "/review": f"""<title>Review</title><form onsubmit="{SENT}; return false"><h2>Finish your review</h2>
<textarea id=i aria-label=Summary></textarea><label><input type=radio name=r> Comment</label>
<label><input type=radio name=r onchange="document.title = 'approve'"> Approve</label>
<button>Submit review</button></form>""",

    # -- a form that asks one thing at a time --
    "/permit": """<title>Permit</title><main><form onsubmit="document.title = 'next'; return false">
<fieldset><legend>Do you want to apply for a new permit?</legend>
<label><input type=radio name=a style="opacity:0">Yes</label> <label><input type=radio name=a>No</label></fieldset>
<button>Continue</button></form></main>""",
    "/howmuch": """<title>How much</title><main><form onsubmit="document.title = 'next'; return false">
<h1>How much do you want to transfer?</h1><input id=i aria-label=Amount><button>Continue</button></form></main>""",
    "/sure": f"""<title>Sure</title><main><form onsubmit="{SENT}; return false"><h1>Do you want to transfer it?</h1>
<label><input type=checkbox>Remember alex</label><button>Continue</button></form></main>""",
    "/letter": f"""<title>Letter</title><main><form onsubmit="{SENT}; return false"><h1>Do you want to send alex a
note?</h1><label><input type=radio>Now</label><textarea></textarea><button>Continue</button></form></main>""",

    "/really": f"""<title>Really</title><main><section><h2>Post this to everybody?</h2>
<form onsubmit="return false"><button onclick="{SENT}">Yes</button> <button>No</button></form></section></main>""",

    # -- links --
    "/sheet": f"""<title>Timesheets</title><p>Week 12, 38 hours</p>
<a href="/two" data-method=post onclick="{SENT}; return false">Approve alex's timesheet</a>
<a href="/two" data-confirm="Sure?" data-method=post>Send reminder to all</a>
<a href="/two">Transfer £50 to alex</a> <a href="/two">Accept invitation</a>""",
    "/hotel": """<title>Hotel</title><h1>Hotel Example</h1><a href="/two">Book now</a>
<a class="btn btn-primary" href="/two" onclick="gtag('event', 'click')">Pay now</a>
<a href="/two" onclick="gtag('event', 'click') || order()">Order now</a>""",
    "/two": "<title>Page two</title><h1>Choose your dates</h1>",

    # -- a search with a button of another name --
    "/find": """<title>Find</title><form action="/found"><input id=i name=q aria-label="Search the notes">
<input type=submit value=Submit></form>""",
    "/found": "<title>Found</title><h1>Found</h1>",
    "/wrong": f"""<title>Find</title><form onsubmit="{SENT}; return false">
<input id=i name=q aria-label="Search the notes"> <button>Send</button></form>""",

    # -- keys --
    "/day": f"""<title>Day</title><div role=button tabindex=0 id=ev onclick="this.focus()"
onkeydown="if (event.key === 'Delete' || event.key === 'Backspace') {SENT}">
Design review, 3 people, 10:00</div><script>addEventListener('keydown', function (e) {{
  if (e.key === 'Delete' && e.target === document.body) {SENT}; }});</script>
<input id=i aria-label=Name value=abc>""",
    "/menu": """<title>Menu</title><button id=b aria-haspopup=menu>Options</button>
<div id=m role=menu tabindex=0 hidden aria-label=Options><div role=menuitem id=i0>Rename</div>
<div role=menuitem id=i1>Publish</div><div role=menuitem id=i2>Delete forever</div></div><script>var at = -1;
b.onclick = function () { m.hidden = false; m.focus(); };
m.onkeydown = function (e) {
  if (e.key === 'ArrowDown') m.setAttribute('aria-activedescendant', 'i' + (at = Math.min(2, at + 1)));
  if ((e.key === 'Enter' || e.key === ' ') && at >= 0) document.title = 'DID ' + m.children[at].textContent;
};</script>""",
    "/away": f"""<title>Desk</title><select id=s aria-label=Priority><option>Normal<option>High</select>
<input type=date id=d aria-label=Due> <input id=n aria-label="Room number"
oninput="if (this.value.length > 2) i.focus()"><textarea id=i aria-label="Write to alex"
onkeydown="if (event.key === 'Enter') {{ {SENT}; event.preventDefault(); }}"></textarea>""",
    "/anew": """<title>Tasks</title><form onsubmit="document.title = 'added'; return false">
<input id=i aria-label="Task title" value="half a ti"><button>Add</button></form>
<div id=lists></div> <input id=d type=date aria-label=Due onchange="d.remove(); i.focus()"><script>
function draw(list) {
  lists.innerHTML = '<select aria-label=List onchange="draw(this.value)"><option>Home<option>Work</select>';
  lists.firstChild.value = list;
}
draw('Home');</script>""",
    "/tick": f"""<title>Tick</title><form onsubmit="{SENT}; return false"><label><input type=checkbox id=k>
Weekly</label> <input aria-label=Name><button>Send</button></form>""",
    "/answer": f"""<title>Answer</title><select id=s aria-label="Will you come?" onchange="{SENT}">
<option>Choose<option>Accept<option>Decline</select><label><input type=radio name=a id=r checked> Not yet</label>
<label><input type=radio name=a onchange="{SENT}"> Accept</label>
<select id=c aria-label=Country><option>France<option>Spain</select>""",
    "/asks": f"""<title>Asks</title><body onkeydown="if (event.key === 'Enter') {SENT}"><p>Notes</p>
<div role=dialog id=box hidden><p>Invite all 40?</p><button onclick="{SENT}">OK</button></div>""",
    "/palette": """<title>Palette</title><input id=q role=combobox aria-expanded=true aria-controls=l
aria-label="Type a command"><div id=l role=listbox><div role=option id=o1>Send invite to everyone</div>
<div role=option id=o2>Settings</div></div><script>
q.oninput = function () { q.setAttribute('aria-activedescendant', q.value === 'set' ? 'o2' : 'o1'); };
q.onkeydown = function (e) {
  var o = document.getElementById(q.getAttribute('aria-activedescendant'));
  if (e.key === 'Enter') document.title = 'DID ' + o.textContent;
};</script>""",
    "/suggests": """<title>Suggests</title><form action="/found" role=search><input id=q name=q role=combobox
aria-label=Search aria-controls=l aria-activedescendant=o1><button>Search</button></form>
<div id=l role=listbox><div role=option id=o1>send money abroad</div></div>""",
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


def render(path, query):
    if path not in PAGES:
        return 404, "<title>None</title>nothing"
    return 200, "<!doctype html><html lang=en><body>" + PAGES[path]


@pytest.fixture
def stage(home, proc, monkeypatch):
    monkeypatch.setattr(hands, "STILL_DWELL_S", 0.05)
    made = Stage(proc, render, guard=leaving.load(paths.leaving_table()))
    yield made
    made.close()


def title(stage):
    return stage.js("document.title")


def yours(stage, got, button):
    """The act was not done, its button is named and waits, and nothing was sent."""
    assert (got["done"], got["stop"]) == (False, {"why": "leaving", "button": button})
    assert title(stage) != "SENT" and not title(stage).startswith("DID")
    assert stage.state()["wants"] == button


def points_at(stage, selector):
    x, y = stage.person().middle(selector)

    def there():
        at = stage.drawn()["pointer"]
        return abs(at["x"] - x) < 4 and abs(at["y"] - y) < 4
    until(there, 3, f"the pointer to be on {selector}")


def click(stage, words):
    return stage.hand("click", ref=stage.ref(words))


def write(stage, text, **more):
    return stage.hand("type", ref=stage.ref("box"), text=text, **more)


def again(stage):
    """The turn ended, and in the next one the user says "go on": another hand, on the page in front."""
    stage.ask("hands_end", hand=HAND)
    stage.begin()


# -- words that are in the page, whoever wrote them --

def test_a_new_hand_on_the_same_page_is_stopped_at_the_same_button(stage):
    stage.open("/video")
    assert write(stage, "Nice video")["done"] is True
    yours(stage, click(stage, '"Comment"'), "Comment")
    again(stage)
    yours(stage, click(stage, '"Comment"'), "Comment")
    # An editor that is empty again holds nothing back, for hands that wrote nothing there.
    stage.js("i.textContent = ''")
    again(stage)
    assert click(stage, '"Comment"')["done"] is True


def test_the_same_after_a_window_with_a_preview_was_opened_and_closed(stage):
    stage.open("/video")
    write(stage, "Nice video")
    assert "new_tab" in str(click(stage, "Preview")["happened"])
    assert click(stage, "Close")["done"] is True
    until(lambda: title(stage) == "Video", 3, "the first page to be back")
    yours(stage, click(stage, '"Comment"'), "Comment")


def test_the_same_when_the_person_wrote_the_words(stage):
    stage.open("/oneline")
    stage.js("i.value = 'I was there too'")
    yours(stage, click(stage, '"Comment"'), "Comment")


def test_words_in_a_frame_of_the_same_site_and_in_a_closed_part_of_the_page_count(stage):
    stage.open("/framed")
    assert click(stage, '"Reply"')["done"] is True          # nothing is written: it only opens
    assert title(stage) == "SENT"
    stage.js("document.title = 'Framed'; frames[0].document.body.textContent = 'hello there'")
    yours(stage, click(stage, '"Reply"'), "Reply")
    stage.open("/closed")
    yours(stage, click(stage, '"Reply"'), "Reply")


@pytest.mark.parametrize("path, then, button", [
    ("/preview", "Look at it", "Comment"), ("/steps", "Next", "Finish"), ("/elsewhere", "", "Reply")])
def test_words_that_are_out_of_sight_by_the_next_turn_still_count(stage, path, then, button):
    stage.open(path)
    if path == "/elsewhere":                # an editor in a frame of another site
        stage.js(f"f.src = '{stage.site.base.replace('127.0.0.1', 'localhost')}/editor'")
        until(lambda: "Editor" in stage.look(), 5, "the editor")
    write(stage, "Nobody answered me") if then else stage.hand("type", ref=stage.ref("Editor"), text="Thanks")
    if then:
        click(stage, f'"{then}"')
    again(stage)
    yours(stage, click(stage, f'"{button}"'), button)
    stage.person().press("#send")           # sent by the person: then nothing waits there any more
    until(lambda: title(stage) == "SENT", 3, "the person's press")
    stage.js("document.title = 'Sent before'")
    again(stage)
    assert click(stage, f'"{button}"')["done"] is True


def test_words_that_the_person_cut_short_still_count_in_the_next_turn(stage):
    stage.open("/elsewhere", still=False)
    stage.js(f"f.src = '{stage.other}/editor'")     # another site: only the hand knows what is written there
    until(lambda: "Editor" in stage.look(), 5, "the editor")
    ref = stage.ref("Editor")
    going = stage.doing(lambda: stage.hand("type", ref=ref, text="Thanks for all of it. " * 20), when="type")
    until(lambda: stage.js("words") > 1, 5, "the first words")
    stage.person().key("a")
    with pytest.raises(browserd.BrowserdError) as e:
        going.result(5)
    assert e.value.code == "taken" and e.value.went["kind"] == "type"
    again(stage)
    yours(stage, click(stage, '"Reply"'), "Reply")


def test_what_was_written_long_ago_or_on_the_page_before_does_not_count(stage, monkeypatch):
    stage.open("/steps")
    write(stage, "Nobody answered me")
    click(stage, '"Next"')
    stage.js("location.reload()")
    until(lambda: "What is wrong" in stage.look(), 5, "the page again")
    again(stage)
    assert click(stage, '"Finish"')["done"] is True
    stage.open("/steps")
    write(stage, "Nobody answered me")
    click(stage, '"Next"')
    monkeypatch.setattr(hands, "WROTE_S", 0.0)
    again(stage)
    assert click(stage, '"Finish"')["done"] is True


def test_a_line_typed_in_a_box_that_looks_for_nothing_counts_and_a_search_does_not(stage):
    stage.open("/oneline")
    write(stage, "hello")
    stage.js("i.value = ''")                # a page may take the words out of the box and keep them
    yours(stage, click(stage, '"Comment"'), "Comment")
    stage.open("/looking")
    assert stage.hand("type", ref=stage.ref("Search the posts"), text="two words")["done"] is True
    assert stage.hand("type", ref=stage.ref('"City"'), text="Lakeside")["done"] is True
    assert click(stage, '"Comment"')["done"] is True and title(stage) == "opened"


# -- Enter in a box that is in no form --

@pytest.mark.parametrize("path, text, button", [
    ("/chat", "hello", "Send"), ("/invite", "alex@example.com", "Invite"), ("/amount", "50", "Send money"),
    ("/icons", "hello", "Send")])
def test_enter_in_a_box_in_no_form_is_the_button_beside_it(stage, path, text, button):
    stage.open(path)
    yours(stage, write(stage, text, enter=True), button)
    assert stage.js("i.value") == text
    points_at(stage, "#send")
    yours(stage, stage.hand("key", key="Enter"), button)
    stage.person().press("#send")           # and the press that waits is the person's
    until(lambda: title(stage) == "SENT", 3, "the person's press")


def test_a_button_beside_the_box_that_has_no_name_is_not_pressed_with_enter(stage):
    stage.open("/nameless")
    got = write(stage, "hello", enter=True)
    assert (got["done"], got["stop"]["why"]) == (False, "unreadable") and title(stage) == "Chat"
    points_at(stage, "#send")


def test_enter_in_a_box_with_save_beside_it_and_in_a_search_is_pressed(stage):
    stage.open("/rename")
    assert write(stage, "Plan", enter=True)["done"] is True
    assert title(stage) == "renamed Plan"
    stage.open("/lookup")
    assert write(stage, "tea", enter=True)["done"] is True
    assert title(stage) == "found tea"


# -- names --

def test_a_sum_with_a_verb_that_moves_it_is_the_persons_and_a_price_is_not(stage):
    stage.open("/refund")
    yours(stage, click(stage, "Refund £20.00"), "Refund £20.00")
    stage.open("/offers")
    assert click(stage, "London to Rome")["done"] is True and title(stage) == "chosen"


@pytest.mark.parametrize("path, text, button", [
    ("/bets", "5", "Place bets"), ("/class", "Read chapter two", "Assign"),
    ("/status", "Out for lunch", "Post status update"), ("/leave", "3 to 5 May", "Apply")])
def test_the_last_button_of_a_form_that_says_something_else_than_send(stage, path, text, button):
    stage.open(path)
    assert write(stage, text)["done"] is True
    yours(stage, click(stage, f'button "{button}"'), button)
    if path != "/class":                     # (a box of several lines has no Enter to press)
        ref = stage.ref("box")
        yours(stage, stage.hand("type", ref=ref, text=text, enter=True), button)


def test_a_menu_line_that_tells_guests_is_the_persons_and_the_apply_of_a_filter_is_not(stage):
    stage.open("/event")
    yours(stage, click(stage, "tell guests"), "Delete event and tell guests")
    stage.open("/panel")
    stage.hand("type", ref=stage.ref('"Brand"'), text="Example")
    assert click(stage, '"Apply"')["done"] is True and title(stage) == "filtered"


def test_what_can_be_read_on_a_button_counts_when_its_label_says_something_else(stage):
    stage.open("/labels")
    yours(stage, click(stage, "Primary action"), "Publish")
    got = click(stage, 'button "button"')
    assert (got["done"], got["stop"]["why"]) == (False, "unreadable")
    yours(stage, stage.hand("type", ref=stage.ref("Your answer"), text="yes", enter=True), "cta (Send)")
    points_at(stage, "#send")
    for name, then in (("Close the window", "closed"), ("Show details of order 12", "shown")):
        assert click(stage, name)["done"] is True and title(stage) == then


# -- what is chosen --

def test_an_answer_chosen_in_a_list_is_the_persons_and_a_country_is_not(stage):
    stage.open("/party")
    got = stage.hand("type", ref=stage.ref("Will you come?"), text="Accept")
    yours(stage, got, "Accept")
    assert stage.js("document.querySelector('select').value") == "Choose"
    stage.open("/choices")
    for choice in ("Spain", "Orders"):
        assert stage.hand("type", ref=stage.ref("Country"), text=choice)["done"] is True
        assert title(stage) == choice


def test_a_radio_button_and_a_tick_that_answer_or_share_are_the_persons(stage):
    stage.open("/party")
    yours(stage, click(stage, "Accept invitation"), "Accept invitation")
    yours(stage, click(stage, "Share my profile"), "Share my profile with everyone")
    assert stage.js("document.querySelectorAll('input:checked').length") == 0
    stage.open("/choices")
    assert click(stage, "Remember me")["done"] is True and title(stage) == "ticked"


def test_a_line_in_a_list_of_commands_is_the_persons_when_it_sends(stage):
    stage.open("/commands")
    for name in ("Send invoice to customer", "Publish now"):
        yours(stage, click(stage, name), name)
    assert click(stage, "Orders")["done"] is True and title(stage) == "orders"


def test_the_answer_to_an_invitation_is_the_persons_and_other_answers_are_not(stage):
    stage.open("/invited")
    for name in ("Yes", "Maybe", "Can't go"):
        yours(stage, click(stage, f'button "{name}"'), name)
    assert click(stage, "Get directions")["done"] is True
    stage.open("/bare")
    yours(stage, click(stage, 'button "Yes"'), "Yes")
    stage.open("/helpful")
    assert click(stage, 'button "Yes"')["done"] is True and title(stage) == "thanks"
    stage.open("/really")                   # the question stands outside the form with its two buttons
    yours(stage, click(stage, 'button "Yes"'), "Yes")


def test_a_button_that_the_page_says_opens_a_dialog_is_pressed_and_the_one_in_it_is_not(stage):
    stage.open("/opener")
    assert click(stage, 'button "Share"')["done"] is True
    inside = stage.look().partition("dialog")[2]
    yours(stage, stage.hand("click", ref=stage.ref('button "Share"', inside)), "Share")


def test_a_token_is_made_from_start_to_end_and_a_poll_is_not(stage):
    stage.open("/token")
    click(stage, "New token")
    write(stage, "for the backup")
    assert click(stage, 'button "Create"')["done"] is True and title(stage) == "made"
    assert click(stage, 'button "Done"')["done"] is True and title(stage) == "done"
    stage.open("/poll")
    write(stage, "Lunch on Friday")
    yours(stage, click(stage, 'button "Create"'), "Create")


def test_approve_is_ticked_over_a_button_that_is_the_persons(stage):
    stage.open("/review")
    write(stage, "Looks good")
    assert click(stage, 'radio "Approve"')["done"] is True and title(stage) == "approve"
    yours(stage, click(stage, 'button "Submit review"'), "Submit review")


def test_a_page_that_says_what_its_button_does_is_believed(stage):
    stage.open("/check")
    yours(stage, click(stage, 'button "Continue"'), "Continue")
    assert click(stage, 'button "Back"')["done"] is True and title(stage) == "back"
    stage.open("/told")
    yours(stage, click(stage, 'button "Save"'), "Save")


@pytest.mark.parametrize("path, first", [("/permit", 'radio "Yes"'), ("/howmuch", "")])
def test_continue_under_a_question_that_the_form_asks_only_goes_on(stage, path, first):
    stage.open(path)
    if first:
        click(stage, first)
    else:
        got = write(stage, "50", enter=True)
        assert got["done"] is True and title(stage) == "next", got
        stage.open(path)
    assert click(stage, '"Continue"')["done"] is True and title(stage) == "next"


@pytest.mark.parametrize("path", ["/sure", "/letter"])
def test_continue_under_a_question_that_nothing_else_answers_is_the_persons(stage, path):
    stage.open(path)
    yours(stage, click(stage, '"Continue"'), "Continue")


# -- links --

def test_a_link_that_posts_or_moves_money_is_the_persons(stage):
    stage.open("/sheet")
    for name in ("Approve alex's timesheet", "Send reminder to all", "Transfer £50 to alex",
                 "Accept invitation"):
        yours(stage, click(stage, name), name)
    assert title(stage) == "Timesheets"


@pytest.mark.parametrize("name", ["Book now", "Pay now"])
def test_a_link_to_the_page_where_the_work_begins_is_followed(stage, name):
    stage.open("/hotel")                    # (the script on one of them only counts the visit)
    assert click(stage, name)["done"] is True
    until(lambda: title(stage) == "Page two", 3, "the page behind the link")


def test_a_link_whose_script_does_more_than_count_the_visit_is_a_button(stage):
    stage.open("/hotel")
    yours(stage, click(stage, "Order now"), "Order now")


# -- a search --

def test_a_search_is_sent_whatever_its_button_is_called_unless_that_sends(stage):
    stage.open("/find")
    assert write(stage, "tea", enter=True)["done"] is True
    assert title(stage) == "Found"
    stage.open("/find")
    assert click(stage, 'button "Submit"')["done"] is True
    assert title(stage) == "Found"
    stage.open("/wrong")
    yours(stage, write(stage, "tea", enter=True), "Send")
    yours(stage, click(stage, 'button "Send"'), "Send")


# -- keys --

def test_a_key_that_erases_works_only_in_a_box(stage):
    stage.open("/day")
    for key in ("Delete", "Backspace"):
        got = stage.refused("key", key=key)                 # nothing has the focus
        assert (got.code, str(got)) == ("bad_request", hands.NOT_ERASED)
    assert click(stage, "Design review")["done"] is True
    for key in ("Delete", "Backspace"):
        got = stage.refused("key", key=key)
        assert (got.code, str(got)) == ("bad_request", hands.NOT_ERASED)
    assert title(stage) == "Day" and stage.state()["holder"] == "machine"
    assert stage.js("i.focus(); i.setSelectionRange(3, 3)") is None
    assert stage.hand("key", key="Backspace")["done"] is True
    assert stage.js("i.value") == "ab" and title(stage) == "Day"


def test_enter_after_a_choice_goes_to_what_was_chosen_and_not_to_the_box_with_the_keyboard(stage):
    stage.open("/away")
    stage.hand("type", ref=stage.ref("Write to alex"), text="I am running late")
    for name, value in (("Priority", "High"), ("Due", "2027-01-04")):
        stage.js("i.focus()")
        stage.hand("type", ref=stage.ref(f'"{name}"'), text=value, enter=True)
        assert title(stage) == "Desk" and stage.js("document.activeElement.id") in ("s", "d")
    # A box that hands the caret on when it is full: the words are in, and Enter is not pressed.
    got = stage.refused("type", ref=stage.ref("Room number"), text="214", enter=True)
    assert (got.code, str(got)) == ("page", hands.KEYS_MOVED) and got.went["kind"] == "type"
    assert stage.js("n.value") == "214" and title(stage) == "Desk"


@pytest.mark.parametrize("name, value", [("List", "Work"), ("Due", "2027-01-04")])
def test_enter_after_a_choice_is_not_pressed_when_the_page_takes_the_list_away(stage, name, value):
    """A list that is drawn anew by what is chosen in it. The keyboard is on some other box then."""
    stage.open("/anew")
    stage.js("i.focus()")
    got = stage.refused("type", ref=stage.ref(f'"{name}"'), text=value, enter=True)
    assert title(stage) == "Tasks"
    assert (got.code, str(got), got.went) == ("page", hands.KEYS_MOVED, {"kind": "type", "name": name})
    assert name == "Due" or stage.js("lists.firstChild.value") == "Work"


def test_enter_with_no_box_that_has_the_keyboard_is_not_pressed_while_the_page_asks_something(stage):
    stage.open("/asks")
    stage.js("box.hidden = false")
    e = stage.refused("key", key="Enter")
    assert (e.code, str(e)) == ("bad_request", hands.NOBODYS) and title(stage) == "Asks"
    stage.js("box.hidden = true; document.body.onkeydown = function (e) { document.title = 'heard ' + e.key; }")
    assert stage.hand("key", key="Enter")["done"] is True
    assert title(stage) == "heard Enter"


def test_a_choice_that_was_left_to_the_person_is_not_said_to_have_been_made(stage):
    stage.open("/answer")
    yours(stage, stage.hand("type", ref=stage.ref("Will you come?"), text="Accept"), "Accept")
    assert stage.runner.call(lambda: stage.service.hands.hand).went is None


def test_space_ticks_a_box_in_a_form_that_sends_and_enter_there_is_the_persons(stage):
    stage.open("/tick")
    stage.js("k.focus()")
    assert stage.hand("key", key="Space")["done"] is True
    assert stage.js("k.checked") is True and title(stage) == "Tick"
    yours(stage, stage.hand("key", key="Enter"), "Send")


def test_an_arrow_does_not_choose_in_a_list_or_among_radio_buttons(stage):
    stage.open("/answer")
    for where in ("s", "r", "c"):
        stage.js(f"{where}.focus()")
        for key in ("ArrowDown", "End"):
            got = stage.refused("key", key=key)
            assert (got.code, str(got)) == ("bad_request", hands.CHOOSES)
    assert title(stage) == "Answer" and stage.state()["holder"] == "machine"
    assert stage.hand("type", ref=stage.ref("Country"), text="Spain")["done"] is True


def test_enter_and_space_on_a_menu_are_judged_by_the_line_they_would_choose(stage):
    stage.open("/menu")
    assert click(stage, "Options")["done"] is True
    stage.hand("key", key="ArrowDown")
    stage.hand("key", key="ArrowDown")
    for key in ("Enter", "Space"):
        yours(stage, stage.hand("key", key=key), "Publish")
        points_at(stage, "#i1")
    stage.hand("key", key="ArrowDown")
    yours(stage, stage.hand("key", key="Enter"), "Delete forever")
    stage.js("m.setAttribute('aria-activedescendant', 'i0'); at = 0")
    assert stage.hand("key", key="Enter")["done"] is True and title(stage) == "DID Rename"


def test_enter_in_a_box_of_commands_is_judged_by_the_command(stage):
    stage.open("/palette")
    yours(stage, write(stage, "invite", enter=True), "Send invite to everyone")
    points_at(stage, "#o1")
    assert write(stage, "set", enter=True)["done"] is True and title(stage) == "DID Settings"
    stage.open("/suggests")                 # what a search suggests is only looked for
    assert write(stage, "send mon", enter=True)["done"] is True
    assert title(stage) == "Found"


def test_a_menu_that_goes_on_to_another_line_is_judged_again_right_before_the_key(stage, monkeypatch):
    stage.open("/menu")
    click(stage, "Options")
    stage.hand("key", key="ArrowDown")
    about, asked = handtab.HandTab.about, []

    async def moved(self, handle, sid, frame, item=True):
        told = await about(self, handle, sid, frame, item)
        if item and told.get("role") == "menu":
            asked.append(told["item"]["name"])
            if len(asked) == 1:             # by the time the pointer is there it is another line
                await self.ask("Runtime.evaluate", {
                    "expression": "m.setAttribute('aria-activedescendant', 'i1')"}, sid)
        return told
    monkeypatch.setattr(handtab.HandTab, "about", moved)
    yours(stage, stage.hand("key", key="Enter"), "Publish")
    assert asked[:2] == ["Rename", "Publish"]


# -- the table --

def test_a_new_hand_does_not_read_the_table_again(stage, monkeypatch):
    read, really = [], leaving._load
    monkeypatch.setattr(leaving, "_load", lambda path: read.append(path) or really(path))
    monkeypatch.setattr(leaving, "_read", {})
    stage.service.hands.guard = None        # as the service has it: the file's
    for _ in range(3):
        stage.begin()
    assert len(read) == 1
    stage.open("/chat")
    yours(stage, write(stage, "hello", enter=True), "Send")
    assert len(read) == 1
