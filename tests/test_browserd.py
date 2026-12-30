"""The browser service (src/bombadil/browserd): the real service on a real socket, asked through the blocking client,
first against a stand-in for Chromium's debugging port (tests/browserd_fakes/fake_cdp.py: it speaks the DevTools
commands the service sends, over bombadil.ws.accept), then, where a Chromium can be started here, against a real
headless one showing local pages that imitate Slack's.

Every token in here is built at run time. The connection service's client is faked: `take` is the one thing that
reaches it.
"""

import asyncio
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from browserd_fakes import calendar_pages, chromium, slack_pages
from browserd_fakes.fake_cdp import FakeChrome, FakeElement, FakePage
from browserd_fakes.runner import FakeConnect, ServiceThread
from browserd_fakes.stage import until

from bombadil import browser, paths
from bombadil.browserd import cdp, overlay, service
from bombadil.browserd import client as browserd
from bombadil.connect import client as connect_client
from bombadil.connect import manifest, protocol

COMMAND = Path(__file__).resolve().parents[1] / "bin" / "bombadil-browserd"
TOKEN = slack_pages.app_token()
USER = slack_pages.user_token()
APP_PATTERN = r"xap" + r"p-[A-Za-z0-9-]{20,}"
APP_INTO = {"connection": "slack:w1", "name": "app_token"}
HIDDEN = "xox" + "b-" + "-".join(["4" * 12, "5" * 13, "6" * 24])   # a token-shaped value a page keeps out of sight
HIDDEN_PATTERN = r"xox" + r"b-[A-Za-z0-9-]{20,}"
CRUMB = "c7f29a" * 5      # a value a page carries for itself in a hidden input: not token-shaped, not for anyone to read


class Served:
    def __init__(self, chrome, connect, svc, runner):
        self.chrome, self.connect, self.service, self.runner = chrome, connect, svc, runner

    def request(self, op, timeout=10.0, **args):
        return browserd.request(op, timeout, **args)

    def refused(self, op, **args) -> browserd.BrowserdError:
        with pytest.raises(browserd.BrowserdError) as e:
            self.request(op, **args)
        return e.value

    def open_page(self, page: FakePage) -> str:
        return self.chrome.add_tab(page)


@pytest.fixture
def served(home):
    chrome = FakeChrome().start()
    connect = FakeConnect()
    svc = service.Service(devtools=browser.DevTools(port=chrome.port), connect=connect)
    runner = ServiceThread(svc).start()
    yield Served(chrome, connect, svc, runner)
    runner.stop()
    chrome.stop()


def make_page(text="Make the app", **kw) -> FakePage:
    page = FakePage("https://api.slack.test/apps?new_app=1", "Create app", text, **kw)
    page.elements = [FakeElement("Create", (700, 500, 90, 34)), FakeElement("Cancel", (580, 500, 90, 34))]
    return page


# -- the stand-in browser --

def test_status_and_tabs_say_what_the_browser_has(served):
    assert served.request("status") == {"up": True, "tabs": 0}
    first = served.open_page(make_page())
    second = served.open_page(FakePage("https://api.slack.test/other", "Other"))
    assert served.request("status") == {"up": True, "tabs": 2}
    tabs = served.request("tabs")["tabs"]
    assert {t["id"] for t in tabs} == {first, second}
    assert {"id": first, "url": "https://api.slack.test/apps?new_app=1", "title": "Create app"} in tabs


def test_open_is_the_panels_open_url_and_its_tab_is_the_one_asked_about_after(served):
    other = served.open_page(FakePage("https://api.slack.test/other", "Other", "Not this one"))
    served.chrome.page_factory = lambda url: make_page()
    url = "https://api.slack.test/apps?new_app=1&manifest_json=%7B%22a%22%3A1%7D&more=1"
    tab = served.request("open", url=url)["tab"]
    assert served.chrome.opened == [url]   # whole, not cut at its first "&"
    assert tab["id"] in served.chrome.tabs and tab["id"] != other
    assert served.request("read")["text"] == "Make the app"   # no `tab`: the one `open` made
    assert served.request("read", tab=other)["text"] == "Not this one"


def test_open_asks_the_browser_through_browser_open_url(home):
    """Not a stand-in of its own: the service calls `browser.open_url` with its DevTools, and says what it said."""
    calls = []

    def opener(url, devtools=None):
        calls.append((url, devtools))
        return {"id": "T9", "url": url}
    chrome = FakeChrome().start()
    chrome.add_tab(FakePage("https://example.test/", "x"))
    try:
        svc = service.Service(devtools=browser.DevTools(port=chrome.port), connect=FakeConnect())
        assert svc.opener is browser.open_url
        svc.opener = opener
        runner = ServiceThread(svc).start()
        try:
            assert browserd.request("open", url="https://example.test/a")["tab"] == {"id": "T9", "url": "https://example.test/a"}
            assert calls == [("https://example.test/a", svc.devtools)]
        finally:
            runner.stop()
    finally:
        chrome.stop()


def test_open_says_in_a_sentence_when_the_browser_will_not_open_a_page(served):
    def missing(url, devtools=None):
        raise RuntimeError("chromium is not installed")

    def stuck(url, devtools=None):
        raise RuntimeError("the browser is still starting")
    served.service.opener = missing
    e = served.refused("open", url="https://example.test/")
    assert (str(e), e.code) == ("The browser is not installed on this computer.", "no_browser")
    served.service.opener = stuck
    e = served.refused("open", url="https://example.test/")
    assert (str(e), e.code) == ("The browser would not open the page.", "no_browser")


@pytest.mark.parametrize("url", ["javascript:alert(1)", "file:///etc/passwd", "data:text/html,hi", "https://",
                                 "https://a.test/ b", "", None, 5, "https://a.test/\n", "x" * 9000])
def test_open_takes_web_addresses_only(served, url):
    assert served.refused("open", url=url).code == "bad_request"
    assert served.chrome.opened == []


def test_read_gives_the_visible_text_as_other_peoples_words(served):
    text = "Hello\u200b there\u202e\x07 \nsecond line\n\n\n\nthird"
    served.open_page(make_page(text, selectors={"#note": "A note"}))
    page = served.request("read")
    assert page["untrusted"] is True and page["url"].startswith("https://api.slack.test/")
    assert page["title"] == "Create app"
    assert page["text"] == "Hello there\nsecond line\n\nthird"   # made plain: nothing invisible or reordering
    assert served.request("read", selector="#note")["text"] == "A note"
    assert served.refused("read", selector="#nothing").code == "not_found"
    assert served.refused("read", selector="::bad").code == "bad_request"


def test_read_is_cut_at_two_hundred_thousand_characters(served):
    served.open_page(make_page("word " * 100_000))
    assert len(served.request("read")["text"]) <= 200_000


def test_read_hides_anything_shaped_like_a_slack_token(served):
    served.open_page(make_page(f"Your token is {TOKEN} and then {USER}, keep it."))
    text = served.request("read")["text"]
    assert TOKEN not in text and USER not in text
    assert text == "Your token is [token hidden] and then [token hidden], keep it."


def test_the_key_in_a_private_calendar_link_is_hidden_in_the_text_and_in_the_address(served):
    google, outlook = calendar_pages.google_link("Work"), calendar_pages.outlook_link("Work")
    keys = [google.split("private-")[1].split("/")[0], outlook.split("/")[-2]]
    served.open_page(FakePage(google, "Work", f"Secret address\n{google}\nICS: {outlook}\n"
                                              f"HTML: {calendar_pages.outlook_link('Work', 'html')}"))
    page, tabs = served.request("read"), served.request("tabs")["tabs"]
    assert not any(key in json.dumps([page, tabs]) for key in keys)
    assert page["url"] == tabs[0]["url"] == google.replace("private-" + keys[0], "[link hidden]")
    assert page["text"].count("[link hidden]") == 3 and "Secret address\nhttps://calendar.google.com/" in page["text"]


def test_a_page_that_is_named_by_its_address_gives_no_key_back_whatever_is_asked(served):
    """Outlook's published page has no title of its own, and Chromium then names it by its address."""
    link = calendar_pages.outlook_link("Work", "html")
    key, hidden = link.split("/")[-2], link.split("/owa/calendar/")[0] + "/owa/calendar/[link hidden]"
    title = link.removeprefix("https://")
    served.chrome.page_factory = lambda url: FakePage(url, title, f"The published calendar, {TOKEN}")
    answers = {"open": served.request("open", url=link)["tab"], "tabs": served.request("tabs")["tabs"][0],
               "read": served.request("read"), "there": served.request("wait", url=re.escape(key), seconds=3),
               "not there": served.request("wait", url="/elsewhere$", seconds=0)}
    assert key not in json.dumps(answers) and TOKEN not in json.dumps(answers)
    assert {name: answer["url"] for name, answer in answers.items()} == dict.fromkeys(answers, hidden)
    assert answers["tabs"]["title"] == answers["read"]["title"] == hidden.removeprefix("https://")
    assert answers["there"]["matched"] is True and answers["not there"]["matched"] is False


def test_only_what_is_the_key_of_a_private_link_is_hidden():
    for plain in ("https://calendar.google.com/calendar/ical/alex%40example.com/public/basic.ics", "a private-beta",
                  "https://calendar.google.com/calendar/u/0/r/settings", "owa/calendar/", "private-0a1b", "basic.ics"):
        assert service.hide_tokens(plain) == plain
    school = "https://school.example.com/calendar/export_execute.php?userid=4&authtoken=" + "0a1b2c3d" * 4 + "&preset=all"
    assert service.hide_tokens(school) == school.replace("0a1b2c3d" * 4, "[link hidden]")
    cloud = "https://cloud.example.com/index.php/apps/calendar/public-calendars/Ab3dE5gH7jK9mN2p?x=1"
    assert service.hide_tokens(cloud) == cloud.replace("Ab3dE5gH7jK9mN2p", "[link hidden]")


def test_the_key_of_an_outlook_link_is_hidden_when_the_end_of_the_link_was_cut_off():
    link = calendar_pages.outlook_link("Work")
    key = link.split("/")[-2]
    for end in range(link.index(key) + 16, len(link) + 1):
        assert service.hide_tokens(link[:end]) == link[:link.index("owa/calendar/") + 13] + "[link hidden]", end
    for plain in ("https://outlook.office365.com/owa/calendar/Acme@example.com/bookings/s/4f",
                  "https://outlook.office.com/owa/calendar/publish/overview"):
        assert service.hide_tokens(plain) == plain


@pytest.mark.parametrize("piece", ["private-", "owa/calendar/", "owa/calendar/x", "authtoken=", "private-0a1b2c3",
                                   "owa/calendar/x/", "owa/calendar/" + "x" * 299])
def test_hiding_keys_in_the_longest_text_there_is_takes_no_time(piece):
    text = piece * (overlay.MAX_TEXT // len(piece))
    started = time.monotonic()
    service.hide_tokens(text)
    assert time.monotonic() - started < 1.5


def test_find_gives_the_rect_of_the_element_with_the_words(served):
    served.open_page(make_page())
    assert served.request("find", text="create") == {"found": True, "rect": {"x": 700.0, "y": 500.0, "w": 90.0, "h": 34.0}}
    assert served.request("find", text="Nothing like this") == {"found": False, "rect": None}
    assert served.refused("find", text="").code == "bad_request"
    assert served.refused("find").code == "bad_request"
    assert served.refused("find", text="x" * 300).code == "bad_request"


def test_point_draws_one_pointer_and_unpoint_takes_it_away(served):
    tab = served.open_page(make_page())
    assert served.request("point", text="Create", label="Yours: Create") == {"pointed": True}
    first = served.chrome.overlay(tab)
    assert first["label"] == "Yours: Create" and first["element"].label == "Create"
    assert served.request("point", text="Cancel", label="Yours: Cancel") == {"pointed": True}
    assert served.chrome.overlay(tab)["label"] == "Yours: Cancel"      # one pointer, not two
    assert served.request("point", text="Not there", label="Yours: x") == {"pointed": False}
    assert served.chrome.overlay(tab) is None                          # and not a stale one for something else
    served.request("point", text="Create", label="Yours: Create")
    assert served.request("unpoint") == {}
    assert served.chrome.overlay(tab) is None


def test_point_by_selector_and_what_it_will_not_take(served):
    tab = served.open_page(make_page())
    served.chrome.page(tab).elements.append(FakeElement("x", (1, 1, 10, 10), selector="#save"))
    assert served.request("point", selector="#save", label="Yours: Save") == {"pointed": True}
    for args in ({"label": "Yours"}, {"text": "Create", "selector": "#save", "label": "Yours"},
                 {"text": "Create"}, {"text": "Create", "label": "x" * 80}, {"text": "Create", "label": "Y", "ttl": 0},
                 {"text": "Create", "label": "Y", "ttl": 9999}, {"text": "Create", "label": "Y", "ttl": "20"},
                 {"selector": "javascript:alert(1)", "label": "Y"}, {"selector": "a" * 300, "label": "Y"},
                 {"selector": "a\nb", "label": "Y"}):
        assert served.refused("point", **args).code == "bad_request", args


def test_a_pointer_goes_at_its_time_and_when_the_page_is_replaced(served):
    tab = served.open_page(make_page())
    served.request("point", text="Create", label="Yours: Create", ttl=0.5)
    until(lambda: served.chrome.overlay(tab) is None, 5, "the pointer to go at its time")
    until(lambda: not served.runner.call(lambda: dict(served.service._timers)), 5, "the service's timer to be done")
    served.request("point", text="Create", label="Yours: Create", ttl=60)
    assert served.runner.call(lambda: list(served.service._timers)) == [tab]
    served.chrome.navigate(tab, FakePage("https://api.slack.test/apps/A0ACME1234/", "App"))
    assert served.chrome.overlay(tab) is None
    until(lambda: not served.runner.call(lambda: dict(served.service._timers)), 5,
          "the navigation to be heard and the timer put away")


def test_a_page_whose_own_timers_are_held_back_still_loses_the_pointer(served):
    """The page takes the pointer away itself; this is for a page (a hidden tab) whose timers do not run."""
    tab = served.open_page(make_page())
    served.chrome.page(tab).hold_timers = True
    served.request("point", text="Create", label="Yours: Create", ttl=0.5)
    assert served.chrome.overlay(tab) is not None
    until(lambda: served.chrome.overlay(tab) is None, 5, "the service to take the pointer away")


def test_wait_returns_when_the_page_is_there_and_says_no_when_it_is_not(served):
    tab = served.open_page(make_page())
    started = time.monotonic()
    assert served.request("wait", url=r"/apps\?new_app", seconds=3)["matched"] is True
    assert time.monotonic() - started < 1.5
    started = time.monotonic()
    assert served.request("wait", url=r"/apps/A[A-Z0-9]+", seconds=0.7) == {
        "matched": False, "url": "https://api.slack.test/apps?new_app=1"}
    assert 0.6 < time.monotonic() - started < 3
    threading.Timer(0.5, served.chrome.navigate, (tab, FakePage("https://api.slack.test/apps/A0ACME1234/", "App",
                                                                 "Basic Information"))).start()
    got = served.request("wait", url=r"/apps/A[A-Z0-9]+", text="basic information", seconds=10)
    assert got == {"matched": True, "url": "https://api.slack.test/apps/A0ACME1234/"}


def test_wait_needs_something_to_wait_for_and_a_pattern_that_is_one(served):
    served.open_page(make_page())
    assert served.refused("wait", seconds=1).code == "bad_request"
    assert served.refused("wait", url="(", seconds=1).code == "bad_request"
    assert served.refused("wait", url="a" * 400, seconds=1).code == "bad_request"
    assert served.request("wait", text="make the app", seconds=0)["matched"] is True   # one look, no waiting


def test_take_hands_the_first_match_to_the_connection_service_and_nothing_comes_back(served, capsys):
    served.open_page(make_page(f"Nothing here.\nToken: {TOKEN}\n", inputs=["", USER]))
    answers = [served.request("take", pattern=APP_PATTERN, into=APP_INTO)]
    answers.append(served.request("take", pattern=r"xox" + r"p-[A-Za-z0-9-]{20,}",
                                  into={"connection": "slack:w1", "name": "user_token"}))
    assert answers == [{"stored": True}, {"stored": True}]
    assert served.connect.calls == [("store_secret", {"connection": "slack:w1", "name": "app_token", "value": TOKEN}),
                                    ("store_secret", {"connection": "slack:w1", "name": "user_token", "value": USER})]
    seen = capsys.readouterr()
    for secret in (TOKEN, USER):
        assert secret not in json.dumps(answers) + seen.out + seen.err
        assert secret not in repr(vars(served.service))   # and nothing keeps it


def test_take_finds_a_token_in_a_field_the_text_does_not_show(served):
    served.open_page(make_page("Nothing to see.", inputs=[TOKEN]))
    assert served.request("take", pattern=APP_PATTERN, into=APP_INTO) == {"stored": True}
    assert served.connect.calls[0][1]["value"] == TOKEN


def test_take_says_what_it_could_not_do_in_a_sentence(served):
    served.open_page(make_page("Nothing here."))
    assert served.request("take", pattern=APP_PATTERN, into=APP_INTO) == {
        "stored": False, "found": False, "why": "Nothing on the page looks like that."}
    assert served.connect.calls == []
    served.chrome.page(next(iter(served.chrome.tabs))).text = f"Token {TOKEN}"
    served.connect.fail = connect_client.ConnectError("Slack would not take that one.", "bad_request")
    assert served.request("take", pattern=APP_PATTERN, into=APP_INTO) == {
        "stored": False, "found": True, "why": "Slack would not take that one."}
    served.connect.fail = connect_client.ConnectUnavailable("no socket")
    assert served.request("take", pattern=APP_PATTERN, into=APP_INTO)["why"] == "Connections are not running yet."


def test_a_value_never_comes_back_even_when_the_connection_service_says_it(served, capsys):
    served.open_page(make_page(f"Token {TOKEN}"))
    served.connect.fail = connect_client.ConnectError(f"Not this one: {TOKEN}", "bad_request")
    got = served.request("take", pattern=APP_PATTERN, into=APP_INTO)
    assert got == {"stored": False, "found": True, "why": "Connections would not take it."}
    served.connect.fail = RuntimeError(f"it broke on {TOKEN}")
    got = served.request("take", pattern=APP_PATTERN, into=APP_INTO)
    assert got == {"stored": False, "found": True, "why": "Connections could not take it just now."}
    seen = capsys.readouterr()
    assert TOKEN not in seen.out + seen.err and "RuntimeError" in seen.err   # the kind of failure is logged, not its text


def test_take_only_takes_from_a_page_whose_address_is_the_one_asked_for(served):
    """The address is looked at in the same look as the page's text, so a page the person has gone on to is never taken
    from, whatever the caller saw a moment before."""
    page = make_page(f"Token {TOKEN}")
    served.open_page(page)
    here = rf"{page.url.split('?')[0]}"
    elsewhere = {"url": r"/apps/A0OTHER999(?:[/?#]|$)"}
    assert served.request("take", pattern=APP_PATTERN, into=APP_INTO, **elsewhere) == {
        "stored": False, "found": False, "why": "Nothing on the page looks like that."}
    assert served.connect.calls == []
    assert served.request("take", pattern=APP_PATTERN, into=APP_INTO, url=re.escape(here)) == {"stored": True}
    assert served.connect.calls[0][1]["value"] == TOKEN
    for bad in ("(", "", "a" * 400, 3):
        assert served.refused("take", pattern=APP_PATTERN, into=APP_INTO, url=bad).code == "bad_request", bad


def test_take_checks_what_it_is_asked_to_do(served):
    served.open_page(make_page(f"Token {TOKEN}"))
    for args in ({"pattern": "("}, {"pattern": ""}, {"pattern": "a" * 400},
                 {"pattern": APP_PATTERN, "into": {"connection": "../x", "name": "app_token"}},
                 {"pattern": APP_PATTERN, "into": {"connection": "slack:w1", "name": "App Token"}},
                 {"pattern": APP_PATTERN, "into": {"connection": "slack:w1", "name": "app_token", "extra": 1}},
                 {"pattern": APP_PATTERN, "into": "slack:w1"}, {"pattern": APP_PATTERN, "into": None}):
        args.setdefault("into", APP_INTO)
        assert served.refused("take", **args).code == "bad_request", args
    assert served.connect.calls == []


def test_a_match_too_long_to_be_a_token_is_not_taken(served):
    served.open_page(make_page("a" * 5000))
    assert served.request("take", pattern="a+", into=APP_INTO)["found"] is False
    assert served.connect.calls == []


def test_take_offers_the_next_match_only_when_the_one_before_is_refused(served):
    """The connection service refuses a calendar another connection has; a page may list several."""
    values = [f"tok-{i:04d}" for i in range(12)]
    page = make_page(f"{values[0]} {values[0]} {values[1]}", inputs=values[2:])
    served.open_page(page)
    store = served.connect.request

    def offered():
        got = served.request("take", pattern="tok-[0-9]{4}", into=APP_INTO)
        values_offered = [c[1]["value"] for c in served.connect.calls]
        served.connect.calls.clear()
        return got, values_offered

    def refusing(*refused, code="refused"):
        def request(op, timeout=2.0, **args):
            store(op, timeout, **args)
            if args["value"] in refused:
                raise connect_client.ConnectError("That calendar is already connected.", code)
            return {"stored": True}
        served.connect.request = request

    refusing(*values[:3])
    assert offered() == ({"stored": True}, values[:4])              # each once, in the page's order, and no further
    refusing(*values, code="bad_request")
    assert offered() == ({"stored": False, "found": True, "why": "That calendar is already connected."}, values[:1])
    refusing(*values)
    assert offered() == ({"stored": False, "found": True, "why": "That calendar is already connected."},
                         values[:service.MAX_TAKES])


def test_a_peer_of_another_uid_is_refused(served, monkeypatch):
    served.open_page(make_page())
    assert oct(paths.browserd_socket().stat().st_mode & 0o777) == "0o600"
    real = service.peer_creds
    monkeypatch.setattr(service, "peer_creds", lambda sock: (os.getpid(), os.getuid() + 1))
    commands = len(served.chrome.commands)
    with pytest.raises(browserd.BrowserdUnavailable):
        served.request("read")
    assert served.runner.call(lambda: len(served.service.clients)) == 0
    assert len(served.chrome.commands) == commands   # nothing reached the browser
    monkeypatch.setattr(service, "peer_creds", lambda sock: (0, -1))   # the kernel could not say
    with pytest.raises(browserd.BrowserdUnavailable):
        served.request("tabs")
    monkeypatch.setattr(service, "peer_creds", real)
    assert served.request("status")["up"] is True


@pytest.mark.parametrize("how", ["in a turn", "cannot be looked at", "unnamed"])
def test_a_peer_inside_an_agents_turn_is_refused_for_every_op_and_nothing_reaches_the_browser_or_the_service(
        served, monkeypatch, how):
    """`take` writes a token of its own choosing into a connection, and `open` and `point` choose the page: a turn's
    process may not ask, and what cannot be told from one is refused with it."""
    served.open_page(make_page(f"Token {TOKEN}"))
    commands = len(served.chrome.commands)
    real = service.peer_creds
    if how == "unnamed":
        monkeypatch.setattr(service, "peer_creds", lambda sock: (0, os.getuid()))
    else:
        def turn(pid):
            if how == "in a turn":
                return True
            raise FileNotFoundError(pid)
        served.service.in_turn = turn
    for op, args in (("status", {}), ("tabs", {}), ("read", {}), ("open", {"url": "https://api.slack.test/x"}),
                     ("point", {"text": "Create", "label": "Here"}), ("take", {"pattern": APP_PATTERN, "into": APP_INTO})):
        err = served.refused(op, **args)
        assert err.code == "refused" and "not an agent's turn" in str(err), (op, str(err))
    assert len(served.chrome.commands) == commands and served.chrome.opened == [] and served.connect.calls == []
    monkeypatch.setattr(service, "peer_creds", real)
    served.service.in_turn = lambda pid: False
    assert served.request("status")["up"] is True                          # the person's own process still asks


def test_a_process_that_joins_a_turn_after_it_connected_is_refused_at_its_next_request(served):
    served.open_page(make_page())
    sock = socket.socket(socket.AF_UNIX)
    sock.connect(str(paths.browserd_socket()))
    try:
        reader = sock.makefile("rwb")
        reader.write(b'{"id": 1, "op": "status"}\n')
        reader.flush()
        assert json.loads(reader.readline())["ok"] is True
        served.service.in_turn = lambda pid: True        # (the same process, now in a turn)
        reader.write(b'{"id": 2, "op": "status"}\n')
        reader.flush()
        answer = json.loads(reader.readline())
        assert answer["ok"] is False and answer["code"] == "refused"
        assert reader.readline() == b""                  # and the connection is closed
    finally:
        sock.close()


def test_the_peer_uid_is_the_kernels_word_for_who_is_on_the_other_end(tmp_path):
    a, b = socket.socketpair(socket.AF_UNIX)
    with a, b:
        assert service.peer_uid(a) == os.getuid()
    assert service.peer_uid(object()) == -1


def test_callers_pass_data_never_code(served):
    served.open_page(make_page())
    for key in ("script", "expression", "js", "code", "eval", "function"):
        assert served.refused("read", **{key: "document.cookie"}).code == "bad_request"
        assert served.refused("find", text="Create", **{key: "1"}).code == "bad_request"
    assert served.chrome.evaluated == []   # not one of them reached the page
    hostile = '"); window.pwned = 1; ("'
    served.request("find", text=hostile)
    served.request("point", text=hostile, label=hostile[:50], ttl=1)
    served.request("wait", text=hostile, seconds=0)
    assert served.refused("read", selector="javascript:alert(1)").code == "bad_request"
    assert served.refused("read", selector="a" * 300).code == "bad_request"
    seen = served.chrome.evaluated
    assert len(seen) == 3
    for _tab, expression in seen:
        name, args, function = overlay.parse(expression)
        assert function == overlay.SCRIPTS[name]   # the fixed script, as it is in overlay.py
        assert hostile in args.values() or hostile[:50] in args.values()
        assert expression.isascii() and expression.count("\n") == overlay.SCRIPTS[name].count("\n") + 2
        assert expression == overlay.expression(name, args)   # and the data is the one JSON literal after it


def test_a_script_the_stand_in_does_not_know_is_not_run_by_it(served):
    """The stand-in only runs the fixed scripts: that is what the test above leans on."""
    tab = served.open_page(make_page())

    async def go():
        session = await cdp.Session.open(tab, f"ws://127.0.0.1:{served.chrome.tab(tab).port}/x", lambda *a: None)
        try:
            with pytest.raises(cdp.Failed):
                await session.evaluate("document.cookie")
        finally:
            await session.close()
    asyncio.run(go())


def test_a_tab_that_is_gone_is_a_sentence(served):
    assert (str(served.refused("read")), served.refused("read").code) == ("There is no page open.", "no_tab")
    tab = served.open_page(make_page())
    assert served.request("read")["text"] == "Make the app"   # the connection to the tab is made now
    served.chrome.close_tab(tab)
    for op, args in (("read", {}), ("find", {"text": "Create"}), ("wait", {"text": "x", "seconds": 1}),
                     ("unpoint", {}), ("point", {"text": "Create", "label": "Y"}),
                     ("take", {"pattern": "a", "into": APP_INTO})):
        e = served.refused(op, tab=tab, **args)
        assert (str(e), e.code) == ("That page is gone.", "no_tab"), op
    e = served.refused("read", tab="NOPE")
    assert (str(e), e.code) == ("That page is gone.", "no_tab")
    assert served.refused("read", tab="../x").code == "bad_request"


def test_a_page_open_made_that_is_closed_is_gone_and_no_other_page_is_read_in_its_place(served):
    """With no `tab` a request means the page `open` made. When that page is closed it is "gone", said once: the
    person's other pages are not the ones a pointer or a read was meant for."""
    other = served.open_page(FakePage("https://example.test/mail", "Mail", "Words that are not for this"))
    served.chrome.page_factory = lambda url: make_page()
    tab = served.request("open", url="https://api.slack.test/apps?new_app=1")["tab"]["id"]
    assert served.request("read")["text"] == "Make the app"
    served.chrome.close_tab(tab)
    for op, args in (("read", {}), ("find", {"text": "Create"}), ("point", {"text": "Create", "label": "Yours: Create"}),
                     ("wait", {"text": "x", "seconds": 0}), ("unpoint", {}), ("take", {"pattern": "a", "into": APP_INTO})):
        served.runner.call(lambda: setattr(served.service, "current", tab))   # as it was when the page was closed
        e = served.refused(op, **args)
        assert (str(e), e.code) == ("That page is gone.", "no_tab"), op
    assert all(t != other for t, _expression in served.chrome.evaluated)   # nothing was run on the other page
    assert served.runner.call(lambda: served.service.current) is None
    assert served.request("read")["text"] == "Words that are not for this"   # nothing opened since: the first page


def test_a_tab_closed_while_waiting_ends_the_wait_with_a_sentence(served):
    tab = served.open_page(make_page())
    served.request("read")
    threading.Timer(0.5, served.chrome.close_tab, (tab,)).start()
    e = served.refused("wait", text="never there", seconds=10, tab=tab)
    assert e.code == "no_tab"


def test_no_browser_running_is_a_sentence_and_a_code(home):
    port = chromium.free_port()   # nothing listens
    svc = service.Service(devtools=browser.DevTools(port=port), connect=FakeConnect())
    runner = ServiceThread(svc).start()
    try:
        assert browserd.request("status") == {"up": False, "tabs": 0}
        for op, args in (("tabs", {}), ("read", {}), ("find", {"text": "x"}), ("wait", {"text": "x", "seconds": 0}),
                         ("point", {"text": "x", "label": "y"}), ("take", {"pattern": "a", "into": APP_INTO})):
            with pytest.raises(browserd.BrowserdError) as e:
                browserd.request(op, **args)
            assert (str(e.value), e.value.code) == ("The browser is not running.", "no_browser"), op
    finally:
        runner.stop()


def test_a_browser_that_goes_away_mid_session(served):
    served.open_page(make_page())
    assert served.request("read")["text"] == "Make the app"
    served.chrome.stop()
    assert served.request("status") == {"up": False, "tabs": 0}
    assert served.refused("read").code == "no_browser"


def test_a_page_that_does_not_answer_is_a_sentence_and_a_wait_goes_on_to_its_end(served, monkeypatch):
    monkeypatch.setattr(cdp, "EVALUATE_S", 0.4)
    tab = served.open_page(make_page())
    served.chrome.tab(tab).stall = True
    e = served.refused("read")
    assert (str(e), e.code) == ("The page did not answer.", "page")
    assert served.request("wait", text="x", seconds=0.5)["matched"] is False
    served.chrome.tab(tab).stall = False
    assert served.request("read")["text"] == "Make the app"


def test_a_page_that_is_being_replaced_under_a_script_is_asked_again(served):
    tab = served.open_page(make_page())
    served.chrome.tab(tab).errors = ["Execution context was destroyed, most likely because of a navigation."]
    assert served.request("read")["text"] == "Make the app"
    served.chrome.tab(tab).errors = ["Something else broke"] * 3
    e = served.refused("read")
    assert (str(e), e.code) == ("The page could not be read just now.", "page")


def test_only_a_debugging_address_on_this_computer_is_connected_to(served):
    served.open_page(make_page())
    served.chrome.ws_host = "192.0.2.7"
    e = served.refused("read")
    assert (str(e), e.code) == ("That page cannot be reached.", "no_tab")


def test_lines_that_are_not_requests_are_answered_not_fatal(served):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(str(paths.browserd_socket()))
        f = s.makefile("rwb")
        for line, code in ((b"not json\n", "bad_request"), (b"[1]\n", "bad_request"),
                           (b'{"id": 1, "op": "click"}\n', "bad_request"),
                           (b'{"id": 2, "op": "read", "tab": 5}\n', "bad_request")):
            f.write(line)
            f.flush()
            answer = json.loads(f.readline())
            assert answer["ok"] is False and answer["code"] == code
            assert answer["error"].endswith(".") and "!" not in answer["error"]
        f.write(b'{"id": 3, "op": "status"}\n')
        f.flush()
        assert json.loads(f.readline()) == {"id": 3, "ok": True, "result": {"up": True, "tabs": 0}}
        f.write(b"x" * ((1 << 20) + 10) + b"\n")
        f.flush()
        assert json.loads(f.readline())["error"] == "That request is too long."


def test_one_service_per_socket(served):
    with pytest.raises(service.AlreadyRunning):
        asyncio.run(service.Service(devtools=served.service.devtools, connect=FakeConnect()).serve())
    assert browserd.request("status")["up"] is True   # and the first is untouched


def test_the_socket_is_taken_away_when_the_service_stops(home):
    chrome = FakeChrome().start()
    try:
        runner = ServiceThread(service.Service(devtools=browser.DevTools(port=chrome.port))).start()
        assert paths.browserd_socket().is_socket()
        runner.stop()
        assert not paths.browserd_socket().exists()
    finally:
        chrome.stop()


# -- the client --

def test_the_client_says_so_when_the_service_is_not_running(home):
    with pytest.raises(browserd.BrowserdUnavailable) as e:
        browserd.request("status")
    assert str(e.value) == "The browser service is not running."
    assert browserd.notify("unpoint") is False


def test_the_client_wait_takes_its_length_as_seconds_and_its_own_limit_from_it(served, monkeypatch):
    sent = []
    real = browserd.Connection.request

    def spy(self, op, timeout=None, **args):
        sent.append((op, timeout, args))
        return real(self, op, timeout, **args)
    monkeypatch.setattr(browserd.Connection, "request", spy)
    served.open_page(make_page())
    assert browserd.request("wait", text="make the app", seconds=1.5)["matched"] is True
    assert browserd.request("wait", 4.0, text="make the app", seconds=1)["matched"] is True
    assert sent[0][0] == "wait" and sent[0][1] == pytest.approx(6.5, abs=0.1)
    assert sent[0][2] == {"text": "make the app", "seconds": 1.5}
    assert sent[1][1] == pytest.approx(4.0, abs=0.1) and sent[1][2] == {"text": "make the app", "seconds": 1}


def test_the_client_times_out_on_a_service_that_does_not_answer(tmp_path):
    path = tmp_path / "quiet.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(path))
    server.listen(1)
    try:
        with browserd.Connection(path, timeout=0.5) as conn:
            started = time.monotonic()
            with pytest.raises(browserd.BrowserdUnavailable):
                conn.request("status", 0.4)
            assert time.monotonic() - started < 2
            with pytest.raises(browserd.BrowserdUnavailable):   # and the connection is closed, not confused
                conn.request("status")
    finally:
        server.close()


# -- the command --

class Command:
    """`bin/bombadil-browserd` run from the checkout as a process, answering on the test's own socket."""

    def __init__(self, devtools_port: int):
        self.proc = subprocess.Popen([sys.executable, str(COMMAND)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True,
                                     env={**os.environ, "BOMBADIL_DEVTOOLS_PORT": str(devtools_port)})

    def wait_for_it(self) -> "Command":
        def up():
            assert self.proc.poll() is None, f"the command stopped ({self.proc.returncode}): {self.proc.stderr.read()}"
            try:
                return browserd.request("status", 2.0)
            except browserd.BrowserdUnavailable:
                return None
        until(up, 20, "the command to answer")
        return self

    def stop(self, sig=signal.SIGTERM) -> tuple[int, str]:
        """Signal it and say how it ended: the exit status and what it wrote."""
        if self.proc.poll() is None:
            self.proc.send_signal(sig)
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            raise AssertionError("the command did not stop on the signal") from None
        out, err = self.proc.communicate()
        return self.proc.returncode, out + err


@pytest.fixture
def command(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_CONNECT_SOCKET", str(home / "no-connect.sock"))   # nothing here is the real one
    made = []

    def start(port: int) -> Command:
        made.append(Command(port))
        return made[-1].wait_for_it()
    yield start
    for c in made:
        if c.proc.poll() is None:
            c.proc.kill()
            c.proc.wait()
        for pipe in (c.proc.stdout, c.proc.stderr):
            pipe.close()


def test_the_command_answers_from_a_checkout_and_stops_clean_on_sigterm(served, command):
    served.chrome.page_factory = lambda url: make_page(f"Token {TOKEN}")
    served.runner.stop()   # the test's own in-process service gives way to the command on the same socket
    proc = command(served.chrome.port)
    assert paths.browserd_socket().is_socket() and oct(paths.browserd_socket().stat().st_mode & 0o777) == "0o600"
    assert browserd.request("status") == {"up": True, "tabs": 0}
    tab = browserd.request("open", url="https://api.slack.test/apps?new_app=1")["tab"]
    assert tab["url"] == "https://api.slack.test/apps?new_app=1"
    assert browserd.request("read")["text"] == "Token [token hidden]"
    assert browserd.request("point", text="Create", label="Yours: Create") == {"pointed": True}
    assert served.chrome.overlay(tab["id"])["label"] == "Yours: Create"
    # nothing is listening for the connection service in this test: the take says so in a sentence, and no word of
    # what was on the page is in what the command wrote
    got = browserd.request("take", pattern=APP_PATTERN, into=APP_INTO)
    assert got == {"stored": False, "found": True, "why": "Connections are not running yet."}
    status, written = proc.stop()
    assert status == 0, written
    assert TOKEN not in written and "Traceback" not in written
    assert not paths.browserd_socket().exists()
    with pytest.raises(browserd.BrowserdUnavailable):
        browserd.request("status")


def test_a_second_command_on_the_same_socket_says_so_and_leaves_the_first_alone(served, command):
    served.runner.stop()
    first = command(served.chrome.port)
    second = Command(served.chrome.port)
    second.proc.wait(20)   # it ends by itself
    status, written = second.stop()
    assert status == 1 and "already answering" in written and "Traceback" not in written
    assert browserd.request("status")["up"] is True   # the first is untouched
    assert first.stop()[0] == 0


@pytest.mark.parametrize("args, status", [(["--help"], 0), (["--nope"], 2)])
def test_the_command_takes_no_arguments(home, args, status):
    done = subprocess.run([sys.executable, str(COMMAND), *args], capture_output=True, text=True, timeout=30,
                          stdin=subprocess.DEVNULL, check=False)
    assert done.returncode == status and done.stdout.startswith("bombadil-browserd"), done
    assert not paths.browserd_socket().exists()   # and it did not start answering


# -- a real Chromium --

PAGES = {
    "/make": f"""<!doctype html><html><head><title>Make the app</title></head><body style="margin:0">
<h1>Make the app</h1>
<button id="create" style="margin:40px 120px;padding:10px 20px" onclick="window.clicks=(window.clicks||0)+1">Create</button>
<button id="ghost" style="display:none">Create</button><button id="invisible" style="visibility:hidden">Create now</button>
<button id="long">Create a new app from scratch</button>
<button id="cancel">Cancel</button><a id="link" href="/other">Install to Workspace</a>
<input id="name" placeholder="Token Name"><label>Scope <input id="scope"></label>
<input id="tok" readonly value="{TOKEN}"><textarea id="note">{USER}</textarea>
<div id="hidbox" style="display:none"><input id="hid" readonly value="{HIDDEN}"></div><input type="hidden" value="{HIDDEN}">
<input type="hidden" name="crumb" value="{CRUMB}"><div id="closed" style="display:none">The closed box says {CRUMB}</div>
<input style="visibility:hidden" value="{HIDDEN}"><button style="display:none" data-clipboard-text="{HIDDEN}">Copy</button>
<p id="inline">The token is <code>{USER}</code> <button id="copy">Copy</button></p>
<div style="height:2500px"></div><button id="far" style="margin-left:60px">Generate Token and Scopes</button>
</body></html>""",
    "/other": "<!doctype html><title>Other page</title><h1>Other page</h1><button>Back</button>",
    "/dots": f"""<!doctype html><title>Settings</title><label>Secret address in iCal format
<input id="dots" type="password" readonly value="{calendar_pages.google_link('Work')}"></label>
<input readonly value="https://example.com/read-only"><input id="shown" value="{calendar_pages.google_link('Work')}">""",
}


def render(path, query):
    return (200, PAGES[path]) if path in PAGES else (404, "<h1>Not found</h1>")


@pytest.fixture(scope="module")
def chrome_proc():
    proc = chromium.Chromium()
    try:
        proc.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    yield proc
    proc.stop()


class Real:
    def __init__(self, chrome_proc, home):
        self.proc = chrome_proc
        self.pages = chromium.Pages(render)
        self.connect = FakeConnect()
        self.service = service.Service(devtools=chrome_proc.devtools, connect=self.connect)
        self.runner = ServiceThread(self.service).start()
        self.cdps: list[chromium.Cdp] = []

    def request(self, op, timeout=20.0, **args):
        return browserd.request(op, timeout, **args)

    def refused(self, op, **args) -> browserd.BrowserdError:
        with pytest.raises(browserd.BrowserdError) as e:
            self.request(op, **args)
        return e.value

    def open(self, path="/make") -> str:
        tab = self.request("open", url=self.pages.base + path)["tab"]["id"]
        until(lambda: self.request("wait", url=path, seconds=1)["matched"], 20, "the page to load")
        until(lambda: self.cdp(tab).evaluate("document.readyState") == "complete", 20, "the page to be ready")
        return tab

    def cdp(self, tab: str) -> chromium.Cdp:
        for c in self.cdps:
            if c.tab == tab:
                return c
        found = next(t for t in self.proc.devtools.tabs() if t["id"] == tab)
        c = chromium.Cdp(found["webSocketDebuggerUrl"])
        c.tab = tab
        self.cdps.append(c)
        return c

    def pointer(self, tab: str):
        return self.cdp(tab).evaluate("""(function () {
          var o = document.getElementById('bombadil-pointer');
          if (!o) return null;
          var r = o.getBoundingClientRect(), cs = getComputedStyle(o), chip = o.firstChild;
          return {x: r.left, y: r.top, w: r.width, h: r.height, label: chip.textContent, position: cs.position,
                  events: cs.pointerEvents, z: cs.zIndex, ring: cs.outlineColor, visibility: cs.visibility,
                  count: document.querySelectorAll('[id=bombadil-pointer]').length,
                  chipEvents: getComputedStyle(chip).pointerEvents};
        })()""")

    def rect_of(self, tab: str, element_id: str) -> dict:
        return self.cdp(tab).evaluate(f"(function(){{var r=document.getElementById('{element_id}').getBoundingClientRect();"
                                      "return {x: r.left, y: r.top, w: r.width, h: r.height}})()")

    def close(self):
        self.runner.stop()
        for c in self.cdps:
            c.close()
        for tab in self.proc.devtools.tabs():
            if tab["url"].startswith(self.pages.base) and len(self.proc.devtools.tabs()) > 1:
                self.proc.devtools.close(tab["id"])
        self.pages.stop()


@pytest.fixture
def real(home, chrome_proc):
    env = Real(chrome_proc, home)
    yield env
    env.close()


def near(a: dict, b: dict, slack: float = 1.5) -> bool:
    return all(abs(a[k] - b[k]) <= slack for k in ("x", "y", "w", "h"))


def test_real_open_makes_a_tab_with_the_whole_address(real):
    """The manifest address Slack is opened on is about a thousand characters; the browser gets any address whole,
    and what the service says about a tab is cut at the length every address in its answers is cut at."""
    url = real.pages.base + "/make?" + manifest.creation_url().split("?", 1)[1]
    assert len(url) > 900
    tab = real.request("open", url=url)["tab"]
    until(lambda: real.request("wait", url=r"/make\?new_app=1&manifest_json=", seconds=1)["matched"], 20,
          "the page to load")
    assert next(t for t in real.request("tabs")["tabs"] if t["id"] == tab["id"])["url"] == url
    longer = real.pages.base + "/make?" + "&".join(f"k{i}=%7B%22v%22%3A{i}%7D" for i in range(120))
    assert len(longer) > protocol.MAX_URL
    other = real.request("open", url=longer)["tab"]
    until(lambda: real.request("wait", url=r"/make\?k0=", seconds=1)["matched"], 20, "the longer page to load")
    assert next(t for t in real.proc.devtools.tabs() if t["id"] == other["id"])["url"] == longer   # the browser's own
    cut = next(t for t in real.request("tabs")["tabs"] if t["id"] == other["id"])["url"]
    assert longer.startswith(cut) and len(cut) == protocol.MAX_URL
    assert real.request("status")["up"] is True


def test_real_read_gives_the_visible_text_only(real):
    real.open()
    page = real.request("read")
    assert page["title"] == "Make the app" and page["url"].endswith("/make") and page["untrusted"] is True
    assert "Make the app" in page["text"] and "Generate Token and Scopes" in page["text"]
    assert "Create now" not in page["text"]   # visibility: hidden is not visible text
    assert TOKEN not in page["text"] and USER not in page["text"]   # a token on the page is not given out
    assert "[token hidden]" in page["text"]
    assert real.request("read", selector="h1")["text"] == "Make the app"
    assert real.request("read", selector="#tok")["text"] == "[token hidden]"
    assert real.refused("read", selector="#nothing-like-this").code == "not_found"
    assert real.refused("read", selector="div[").code == "bad_request"


def test_real_read_of_one_element_gives_what_the_person_can_see_and_nothing_the_page_keeps_hidden(real):
    """A hidden input (a crumb the page carries for itself), an element that is not displayed, one that is invisible,
    and a field in a closed box answer as nothing found, as they do for `find` and `point`; so does a selector that
    names nothing. What is shown is read, and a box opened by the page is read once it is open."""
    tab = real.open()
    for selector in ("input[name=crumb]", "input[type=hidden]", "#closed", "#ghost", "#invisible", "#hid", "#hidbox"):
        answer = real.refused("read", selector=selector)
        assert answer.code == "not_found", selector
        assert CRUMB not in str(answer)
    assert CRUMB not in json.dumps(real.request("read"))          # nor does the page's text carry it
    assert real.request("read", selector="#note")["text"] == "[token hidden]"      # a field that is shown is read
    assert real.request("read", selector="#create")["text"] == "Create"
    real.cdp(tab).evaluate("document.getElementById('closed').style.display = 'block'")
    assert CRUMB in real.request("read", selector="#closed")["text"]               # once the page shows it


def test_real_find_picks_the_visible_element_with_the_best_match(real):
    tab = real.open()
    found = real.request("find", text="create")   # case-insensitive; the exact "Create" beats "Create a new app..."
    assert found["found"] and near(found["rect"], real.rect_of(tab, "create"))
    found = real.request("find", text="Create a new")   # part of the words still finds the one that has them
    assert near(found["rect"], real.rect_of(tab, "long"))
    assert real.request("find", text="token name")["found"]   # a placeholder
    assert near(real.request("find", text="Scope")["rect"], real.rect_of(tab, "scope"))   # a label
    assert real.request("find", text="Install to Workspace")["found"]   # a link
    assert real.request("find", text="Create now") == {"found": False, "rect": None}   # not visible
    assert real.request("find", text="Nothing like this") == {"found": False, "rect": None}


def test_real_find_takes_words_as_words_not_as_patterns_or_code(real):
    tab = real.open()
    for hostile in ('"); window.pwned = 1; ("', "a.*b", "(", "[", "\\", "Create (", "x'; alert(1); '"):
        assert real.request("find", text=hostile) == {"found": False, "rect": None}
    assert real.cdp(tab).evaluate("typeof window.pwned") == "undefined"


def test_real_point_draws_one_ring_over_the_element_and_does_not_take_a_click(real):
    tab = real.open()
    assert real.request("point", text="Create", label="Yours: Create", ttl=30) == {"pointed": True}
    ring = real.pointer(tab)
    assert near(ring, real.rect_of(tab, "create"))
    assert (ring["position"], ring["events"], ring["chipEvents"], ring["label"]) == (
        "fixed", "none", "none", "Yours: Create")
    assert int(ring["z"]) >= 2147483647 and ring["ring"] == "rgb(217, 119, 87)" and ring["count"] == 1
    # another point replaces it: still one
    real.request("point", text="Cancel", label="Yours: Cancel", ttl=30)
    ring = real.pointer(tab)
    assert ring["label"] == "Yours: Cancel" and ring["count"] == 1 and near(ring, real.rect_of(tab, "cancel"))
    # a real click in the middle of the ring goes through to the button under it
    real.request("point", text="Create", label="Yours: Create", ttl=30)
    ring = real.pointer(tab)
    real.cdp(tab).click(ring["x"] + ring["w"] / 2, ring["y"] + ring["h"] / 2)
    assert real.cdp(tab).evaluate("window.clicks") == 1
    assert real.pointer(tab) is not None   # and it is still there
    assert real.request("unpoint") == {}
    assert real.pointer(tab) is None
    assert real.request("point", text="Nothing like this", label="Yours: x") == {"pointed": False}


def test_real_pointer_goes_at_its_time(real):
    tab = real.open()
    started = time.monotonic()
    real.request("point", text="Create", label="Yours: Create", ttl=1.5)
    assert real.pointer(tab) is not None
    until(lambda: real.pointer(tab) is None, 8, "the pointer to go")
    assert 1.2 < time.monotonic() - started < 6
    until(lambda: not real.runner.call(lambda: dict(real.service._timers)), 5, "the service's timer to be done")


def test_real_pointer_goes_when_the_page_is_replaced(real):
    tab = real.open()
    real.request("point", text="Create", label="Yours: Create", ttl=60)
    real.cdp(tab).evaluate("location.hash = 'moved'")   # an address change the page makes itself
    until(lambda: real.pointer(tab) is None, 5, "the pointer to go when the address changed")
    real.request("point", text="Create", label="Yours: Create", ttl=60)
    real.cdp(tab).evaluate("location.href = '/other'")
    until(lambda: real.request("wait", url="/other", seconds=1)["matched"], 20, "the other page")
    assert real.pointer(tab) is None
    until(lambda: not real.runner.call(lambda: dict(real.service._timers)), 5, "the timer to be put away")


def test_real_pointer_follows_a_page_that_scrolls_and_one_that_changes(real):
    tab = real.open()
    real.request("point", text="Create", label="Yours: Create", ttl=60)
    before = real.pointer(tab)
    real.cdp(tab).evaluate("window.scrollTo(0, 25)")
    until(lambda: real.pointer(tab)["y"] < before["y"] - 20, 5, "the pointer to follow the scroll")
    assert near(real.pointer(tab), real.rect_of(tab, "create"))
    real.cdp(tab).evaluate("document.getElementById('create').style.marginLeft = '300px'")
    until(lambda: near(real.pointer(tab), real.rect_of(tab, "create")), 5, "the pointer to follow the button")
    real.cdp(tab).evaluate("document.getElementById('create').style.width = '240px'")
    until(lambda: near(real.pointer(tab), real.rect_of(tab, "create")), 5, "the pointer to follow its size")
    # the element drawn again by the page (a framework does): the pointer finds the new one
    real.cdp(tab).evaluate("(function(){var b=document.getElementById('create');var n=b.cloneNode(true);"
                           "n.id='create2';b.parentNode.replaceChild(n,b)})()")
    until(lambda: real.pointer(tab) is not None and near(real.pointer(tab), real.rect_of(tab, "create2")), 5,
          "the pointer to find the button drawn again")


def test_real_pointer_scrolls_to_a_button_nobody_can_see_and_points_at_it(real):
    tab = real.open()
    assert real.cdp(tab).evaluate("window.scrollY") == 0
    assert real.request("point", text="Generate Token and Scopes", label="Yours: Generate", ttl=30) == {"pointed": True}
    assert real.cdp(tab).evaluate("window.scrollY") > 1000
    ring = real.pointer(tab)
    assert ring["visibility"] == "visible" and near(ring, real.rect_of(tab, "far"))
    assert 0 <= ring["y"] < 800


def test_real_a_selector_is_css_and_nothing_else(real):
    tab = real.open()
    hostile = ("a{}", "</script><script>window.pwned = 1</script>", "x'); window.pwned = 1; ('", "a;b", "[onclick=",
               ":nonsense(", "@import url(x)", "a, b, c{", "*) {")
    for selector in hostile:
        assert real.refused("read", selector=selector).code == "bad_request", selector
        assert real.refused("point", selector=selector, label="Yours: x").code == "bad_request", selector
    assert real.cdp(tab).evaluate("typeof window.pwned") == "undefined"
    assert real.request("read", selector="button[id='create']")["text"] == "Create"   # a real selector is taken as one


def test_real_pointer_by_selector(real):
    tab = real.open()
    assert real.request("point", selector="#cancel", label="Yours: Cancel", ttl=30) == {"pointed": True}
    assert near(real.pointer(tab), real.rect_of(tab, "cancel"))
    assert real.request("point", selector="#ghost", label="Yours: x") == {"pointed": False}   # not visible
    assert real.refused("point", selector="div[", label="Yours: x").code == "bad_request"


def test_real_wait_for_an_address_and_for_words(real):
    tab = real.open()
    assert real.request("wait", url=r"/make$", text="generate token", seconds=3)["matched"] is True
    started = time.monotonic()
    assert real.request("wait", url=r"/apps/A", seconds=0.8)["matched"] is False
    assert 0.7 < time.monotonic() - started < 5
    threading.Timer(0.6, lambda: real.cdp(tab).evaluate("location.href = '/other'")).start()
    got = real.request("wait", url="/other$", text="other page", seconds=20)
    assert got["matched"] is True and got["url"].endswith("/other")


def test_real_take_reads_a_token_off_the_page_into_the_connection_service(real, capsys):
    real.open()
    answers = [real.request("take", pattern=APP_PATTERN, into=APP_INTO),
               real.request("take", pattern=r"xox" + r"p-[A-Za-z0-9-]{20,}",
                            into={"connection": "slack:w1", "name": "user_token"})]
    assert answers == [{"stored": True}, {"stored": True}]
    assert [c[1]["value"] for c in real.connect.calls] == [TOKEN, USER]   # the page's own values, whole
    seen = capsys.readouterr()
    assert TOKEN not in json.dumps(answers) + seen.out + seen.err
    assert real.request("take", pattern=r"xoxb-[A-Za-z0-9-]{20,}", into=APP_INTO)["found"] is False


def test_real_take_does_not_take_what_the_page_keeps_hidden(real):
    """A collapsed box or a hidden input is not something the person has been shown: a token-shaped value in one is
    not the token the page is about to give. It is taken once the page shows it."""
    tab = real.open()
    got = real.request("take", pattern=HIDDEN_PATTERN, into=APP_INTO)
    assert got == {"stored": False, "found": False, "why": "Nothing on the page looks like that."}
    assert real.connect.calls == []
    real.cdp(tab).evaluate("document.getElementById('hidbox').style.display = 'block'")
    assert real.request("take", pattern=HIDDEN_PATTERN, into=APP_INTO) == {"stored": True}
    assert real.connect.calls[0][1]["value"] == HIDDEN


def test_real_take_reads_a_field_that_shows_dots_and_one_nobody_can_type_in(real):
    """Google shows a calendar's secret address as dots in a field that cannot be typed in, until the person presses
    the eye. The person sees the field, so its value may be taken; `read` gives out neither the value nor its dots."""
    tab = real.open("/dots")
    link = calendar_pages.google_link("Work")
    pattern = r"https://calendar\.google\.com/\S+/private-[0-9a-f]+/basic\.ics"
    assert real.request("take", pattern=pattern, into={"connection": "calendar:c1", "name": "link"}) == {"stored": True}
    assert real.connect.calls[-1][1]["value"] == link
    into = {"connection": "calendar:c1", "name": "link"}
    assert real.request("take", pattern="https://example[.]com/read-only", into=into) == {"stored": True}
    assert real.connect.calls[-1][1]["value"] == "https://example.com/read-only"
    key = link.split("private-")[1].split("/")[0]
    answers = [real.request("read", tab=tab), real.request("read", tab=tab, selector="#dots"),
               real.request("read", tab=tab, selector="#shown")]
    assert key not in json.dumps(answers) and "[link hidden]" in answers[2]["text"]


def test_real_a_tab_closed_is_a_sentence(real):
    tab = real.open("/other")
    real.request("read", tab=tab)
    real.proc.devtools.close(tab)
    until(lambda: all(t["id"] != tab for t in real.proc.devtools.tabs()), 10, "the tab to close")
    e = real.refused("read", tab=tab)
    assert (str(e), e.code) == ("That page is gone.", "no_tab")


def test_real_the_command_works_against_a_real_browser_and_stops_on_sigterm(home, chrome_proc, command):
    pages = chromium.Pages(render)
    proc = command(chrome_proc.port)
    try:
        tab = browserd.request("open", 30.0, url=pages.base + "/make")["tab"]
        until(lambda: browserd.request("wait", 20.0, url="/make$", text="generate token", seconds=1)["matched"], 20,
              "the page to load")
        assert "Make the app" in browserd.request("read", 20.0)["text"]
        assert browserd.request("point", 20.0, text="Create", label="Yours: Create", ttl=5) == {"pointed": True}
        assert browserd.request("unpoint", 20.0) == {}
        got = browserd.request("take", 20.0, pattern=APP_PATTERN, into=APP_INTO)
        assert got == {"stored": False, "found": True, "why": "Connections are not running yet."}
        status, written = proc.stop()
        assert status == 0, written
        assert TOKEN not in written and USER not in written and not paths.browserd_socket().exists()
    finally:
        pages.stop()
        for t in chrome_proc.devtools.tabs():
            if t["id"] == tab["id"] and len(chrome_proc.devtools.tabs()) > 1:
                chrome_proc.devtools.close(t["id"])


def test_real_no_browser_is_a_sentence(home):
    svc = service.Service(devtools=browser.DevTools(port=chromium.free_port()), connect=FakeConnect())
    runner = ServiceThread(svc).start()
    try:
        with pytest.raises(browserd.BrowserdError) as e:
            browserd.request("read")
        assert (str(e.value), e.value.code) == ("The browser is not running.", "no_browser")
    finally:
        runner.stop()


# -- is a page asking them to sign in (the gate, for browser_wait) --

@pytest.mark.parametrize("page, signing, sure", [
    # An address is enough: these hold only buttons, a list of accounts or a line about an email.
    ({"url": "https://linear.app/login"}, True, True),
    ({"url": "https://id.atlassian.com/login/verify"}, True, True),
    ({"url": "https://accounts.google.com/v3/signin/accountchooser"}, True, True),
    ({"url": "https://accounts.google.com/o/oauth2/auth/oauthchooseaccount"}, True, True),
    ({"url": "https://login.microsoftonline.com/common/oauth2/authorize"}, True, True),
    ({"url": "https://acme.slack.com/checkpoint/challenge"}, True, True),
    ({"url": "https://shop.example.com/", "password": True}, True, True),
    # A page that lets an app in is the machine's to press, not a sign-in to wait out.
    ({"url": "https://accounts.google.com/signin/oauth/consent"}, False, False),
    ({"url": "https://login.microsoftonline.com/common/Consent/Grant"}, False, False),
    # A Log in link is on any page, and a page that is still loading says nothing yet.
    ({"url": "https://shop.example.com/", "words": True}, True, False),
    ({"url": "https://shop.example.com/", "ready": "loading"}, True, False),
    ({"url": "https://app.slack.com/app-settings/T1ACME00/A0ACME1234/general"}, False, False),
])
def test_the_gate_tells_a_sign_in_from_a_page_that_only_mentions_one(page, signing, sure):
    assert service.Service._signing_in(service.Service, page) is signing
    assert service.Service._sign_in_page(page) is sure
