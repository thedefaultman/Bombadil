"""Video calls (src/bombadil/calls.py): which links are one, the window a call opens in, and the pointer on its own
button.

The compositor is a stand-in that answers from lists, and nothing is started. The pointer is tried against the real
browser service on a real socket, over the fake debugging port and once over a real headless Chromium. The pages are
made up: nothing here has met a real call's page.
"""

import json
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest
from browserd_fakes import chromium
from browserd_fakes.fake_cdp import FakeChrome, FakeElement, FakePage
from browserd_fakes.runner import FakeConnect, ServiceThread
from browserd_fakes.stage import POINTED, until

from bombadil import browser, calls
from bombadil.browserd import client as browserd
from bombadil.browserd import service

MEET = "https://meet.google.com/abc-defg-hij"
TEAMS = "https://teams.microsoft.com/l/meetup-join/19%3ameeting_YWJj%40thread.v2/0?context=%7b%22Tid%22%3a%220%22%7d"
ZOOM = "https://acme.zoom.us/j/9123456789?pwd=not-a-real-one"
WEBEX = "https://acme.webex.com/acme/j.php?MTID=m0a1b2c3d4e5f"
JITSI = "https://meet.jit.si/AcmeDesignReview-42"


@pytest.fixture(autouse=True)
def nothing_started(home, monkeypatch):
    """No real compositor, no real chromium, and no call remembered from the test before."""
    monkeypatch.setattr(calls, "shutil", SimpleNamespace(which=lambda name: f"/usr/bin/{name}"))
    calls._started.clear()
    yield
    calls._started.clear()


# -- which links are a call --

@pytest.mark.parametrize("url,service", [
    (MEET, "meet"), ("https://meet.google.com/lookup/acmeweekly", "meet"), (MEET + "?authuser=1", "meet"),
    (TEAMS, "teams"), ("https://teams.live.com/meet/9312345678901?p=x", "teams"), (ZOOM, "zoom"),
    ("https://zoom.us/my/alex.example", "zoom"), ("https://ACME.zoom.us:443/j/9123456789", "zoom"),
    ("https://acme.zoom.us/w/9123456789?tk=x", "zoom"), ("https://zoom.us/s/9123456789", "zoom"),
    ("https://app.zoom.us/wc/9123456789/join", "zoom"), ("https://acme.zoomgov.com/j/1601234567?pwd=x", "zoom"),
    ("https://acme.webex.com/meet/alex.example", "webex"), ("https://acme.webex.com/join/alex", "webex"),
    ("https://acme.webex.com/wbxmjs/joinservice/sites/acme/meeting/download/0a1b?launchApp=true", "webex"),
    ("https://acme.webex.com/webappng/sites/acme/meeting/info/0a1b?isPopupRegisterView=true", "webex"),
    ("https://acme.webex.com/acme/onstage/g.php?MTID=e0a1b2", "webex"),
    ("https://acme.webex.com/acme/k2/j.php?MTID=t0a1b2", "webex"),
    (WEBEX, "webex"), (JITSI, "jitsi")])
def test_a_link_on_a_known_service_is_a_call(url, service):
    assert calls.call_of(url) == {"service": service, "url": url}


@pytest.mark.parametrize("url", [
    "http://meet.google.com/abc-defg-hij", "https://meet.google.com/", "https://alex@meet.google.com/abc-defg-hij",
    "https://meet.google.com.example.com/abc-defg-hij", "https://example.com/meet.google.com/abc-defg-hij",
    "https://meet.google.com:8443/abc-defg-hij", "https://zoom.us.example.com/j/9123456789", "https://zoom.us/pricing",
    "https://webex.com/acme", "javascript:alert(1)//https://meet.google.com/abc", MEET + "\n", MEET + " x",
    "https://meet.google.com:x/abc-defg-hij", "https://zoom.us/j/" + "9" * 2000, "", None, 7, ["x"]])
def test_every_other_link_is_not(url):
    assert calls.call_of(url) is None


@pytest.mark.parametrize("url", [
    "https://meet.google.com/linkredirect?authuser=0&dest=https%3A%2F%2Fexample.com%2Fjoin",
    "https://meet.google.com/landing", "https://meet.google.com/new", MEET + "/linkredirect",
    "https://acme.webex.com/acme/url.php?gourl=https%3A%2F%2Fexample.com", "https://acme.webex.com/acme/j.php?MTID=",
    "https://acme.webex.com/acme/p.php?AT=LO&BU=https%3A%2F%2Fexample.com&MTID=m0a1b2",
    "https://www.webex.com/downloads.html", "https://settings.webex.com/en-us/landing",
    "https://help.webex.com/en-us/article/nk4fk8/Join-a-meeting", "https://acme.webex.com/acme/ldr.php?RCID=0a1b2",
    "https://acme.webex.com/webappng/sites/acme/recording/play/0a1b"])
def test_a_page_of_the_service_that_is_no_meeting_is_not_a_call(url):
    """Some of these send whoever opens them on to an address that the link names."""
    assert calls.call_of(url) is None


@pytest.mark.parametrize("dots", ["..", "%2e%2e", ".%2E", "%2e.", ".", "%2e", "x%2f..", "%5c..%5c", "x%5Cy"])
def test_an_address_a_browser_would_make_another_page_of_is_not_a_call(dots):
    for start in ("https://zoom.us/j/", "https://teams.microsoft.com/l/meetup-join/", "https://teams.live.com/meet/",
                  "https://acme.webex.com/wbxmjs/joinservice/", "https://meet.jit.si/",
                  "https://meet.google.com/lookup/"):
        assert calls.call_of(f"{start}{dots}/oauth/authorize") is None
    assert calls.call_of("https://zoom.us/j/1\\..\\..\\oauth") is None
    assert calls.call_of(f"https://zoom.us/j/9123456789?back={dots}") is not None      # only the path leads elsewhere


def test_the_first_call_in_a_text_is_found_without_the_text_around_it():
    notes = f"Room 4, or online ({MEET}). Slides: https://example.com/slides. Backup: {ZOOM}"
    assert calls.find_call(None, "Room 4", notes) == {"service": "meet", "url": MEET}
    assert calls.find_call(f"<a href='{TEAMS}'>Join</a>") == {"service": "teams", "url": TEAMS}
    assert calls.find_call("https://example.com/a", "", 5) is None
    assert calls.title("meet") == "Meet" and calls.title("something") == "Call"


@pytest.mark.parametrize("page", ["https://help.webex.com/en-us/article/nk4fk8/Join-a-meeting",
                                  "https://www.webex.com/downloads.html", "https://meet.google.com/landing"])
@pytest.mark.parametrize("link", [WEBEX, MEET])
def test_a_page_about_joining_named_before_the_call_is_not_taken_for_it(page, link):
    assert calls.find_call(f"Before the call read {page} please. Then join: {link}")["url"] == link


@pytest.mark.parametrize("text,url", [
    ("Join: {}", ZOOM + "_"), ("({}).", ZOOM + "_"), ("*{}*", ZOOM + "_"),          # the last letter of the passcode
    ("_{}_", ZOOM), ("_*{}*_", ZOOM), ("*{}*", ZOOM), ("*({})*", ZOOM), ("Join: {}, or call", ZOOM),
    ("_The call: {}_", MEET)])                                     # no meeting's code ends in one
def test_an_underscore_at_the_end_is_the_calls_unless_the_text_put_it_there(text, url):
    assert calls.find_call(text.format(url))["url"] == url


# -- the window --

class Desktop:
    """Hyprland answering from lists: what is on special workspaces, which windows there are."""
    available = True

    def __init__(self, showing="", clients=(), other=""):
        self.monitors = [{"name": "DP-2", "focused": False, "specialWorkspace": {"id": -97, "name": other}},
                         {"name": "DP-1", "focused": True, "specialWorkspace": {"id": -98, "name": showing}}]
        self.windows = list(clients)
        self.done = []

    def request(self, command, timeout=10):
        return json.dumps({"j/monitors": self.monitors, "j/clients": self.windows}[command])

    def clients(self):
        return json.loads(self.request("j/clients"))

    def dispatch(self, lua):
        self.done.append(lua)
        return ""

    def spawn(self, cmd, **kw):
        self.done.append(cmd)
        self.kw = kw


def window(url, address="0x55d0c0ffee", workspace="1"):
    return {"class": browser.app_class(url), "address": address, "workspace": {"name": workspace}}


def put_away(name):
    return f'hl.dsp.workspace.toggle_special("{name}")'


def focus(address="0x55d0c0ffee"):
    return f'hl.dsp.focus({{ window = "address:{address}" }})'


@pytest.mark.parametrize("url", [MEET, TEAMS, ZOOM, WEBEX, JITSI])
def test_a_call_opens_in_a_window_of_its_own_in_the_panels_profile(url):
    desk = Desktop()
    assert calls.open_call(url, desk, desk.spawn) == "opened"
    assert desk.done == [browser.app_command(url)] and desk.done[0][-1] == f"--app={url}"
    assert desk.kw["start_new_session"] is True and desk.kw["stdout"] == subprocess.DEVNULL


@pytest.mark.parametrize("url", ["https://example.com/abc-defg-hij", "--gpu-launcher=x", "file:///etc/passwd", None])
def test_what_is_not_a_call_is_not_opened_and_not_repeated(url):
    desk = Desktop(showing="special:browser")
    with pytest.raises(RuntimeError) as e:
        calls.open_call(url, desk, desk.spawn)
    assert str(e.value) == "that is not a call" and desk.done == []


@pytest.mark.parametrize("panel", ["browser", "details", "terminal", "sessions"])
def test_a_panel_that_shows_is_put_away_first_or_the_call_would_open_in_it(panel):
    desk = Desktop(showing=f"special:{panel}")
    calls.open_call(MEET, desk, desk.spawn)
    assert desk.done == [put_away(panel), browser.app_command(MEET)]


def test_a_panel_on_another_monitor_is_left_where_it_is():
    desk = Desktop(other="special:browser")
    calls.open_call(MEET, desk, desk.spawn)
    assert desk.done == [browser.app_command(MEET)]


def test_a_workspace_with_a_name_that_is_not_one_of_ours_never_reaches_lua():
    desk = Desktop(showing='special:x") os.execute("y')
    assert calls.open_call(MEET, desk, desk.spawn) == "opened"
    assert desk.done == [browser.app_command(MEET)]


def test_a_call_that_is_open_is_brought_back_and_not_opened_again():
    others = [window(ZOOM, "0x1"), {"class": "bombadil-browser", "address": "0x2"}, {}]
    desk = Desktop(clients=[*others, window(MEET)])
    assert calls.open_call(MEET + "?authuser=1", desk, desk.spawn) == "brought back"    # the query is no other meeting
    assert desk.done == [focus()]
    desk = Desktop(showing="special:details", clients=[window(MEET)])
    calls.open_call(MEET, desk, desk.spawn)
    assert desk.done == [put_away("details"), focus()]


def test_a_call_on_the_workspace_that_shows_is_not_hidden_to_bring_it_back():
    desk = Desktop(showing="special:notes", clients=[window(MEET, workspace="special:notes")])
    assert calls.open_call(MEET, desk, desk.spawn) == "brought back" and desk.done == [focus()]


def test_a_window_whose_address_is_not_one_is_not_brought_back():
    desk = Desktop(clients=[window(MEET, address='0x1" }) os.execute("x')])
    assert calls.open_call(MEET, desk, desk.spawn) == "opened" and desk.done == [browser.app_command(MEET)]


def test_two_webex_meetings_have_the_same_class_so_neither_is_taken_for_the_other():
    other = WEBEX.replace("MTID=m0", "MTID=m9")
    assert browser.app_class(other) == browser.app_class(WEBEX)
    desk = Desktop(clients=[window(other)])
    assert calls.open_call(WEBEX, desk, desk.spawn) == "opened"


@pytest.fixture
def clock(monkeypatch):
    """The time as `calls` sees it, which only sleeping moves."""
    now = [100.0]
    monkeypatch.setattr(calls, "time", SimpleNamespace(
        monotonic=lambda: now[0], sleep=lambda seconds: now.__setitem__(0, now[0] + seconds)))
    return now


def test_the_webex_call_that_was_opened_last_is_brought_back(clock):
    desk = Desktop()
    assert calls.open_call(WEBEX, desk, desk.spawn) == "opened"
    desk.windows = [window(WEBEX, "0x1")]
    clock[0] += 600
    calls.open_call(MEET, desk, desk.spawn)                         # another service's call in between changes nothing
    desk.done.clear()
    assert calls.open_call(WEBEX, desk, desk.spawn) == "brought back" and desk.done == [focus("0x1")]


def test_a_webex_window_that_may_be_another_meetings_is_not_brought_back(clock):
    other = WEBEX.replace("MTID=m0", "MTID=m9")
    desk = Desktop()
    calls.open_call(other, desk, desk.spawn)
    desk.windows = [window(other, "0x1")]
    clock[0] += 600
    assert calls.open_call(WEBEX, desk, desk.spawn) == "opened"      # the only window is the other meeting's
    desk.windows.append(window(WEBEX, "0x2"))
    clock[0] += 600
    assert calls.open_call(WEBEX, desk, desk.spawn) == "brought back" and desk.done[-1] == focus("0x2")
    desk.windows.pop()                                               # closed, and the other meeting's still there
    assert calls.open_call(WEBEX, desk, desk.spawn) == "opened"
    clock[0] += 600
    assert calls.open_call(other, desk, desk.spawn) == "opened"      # no longer the one that was opened last


def test_a_webex_call_opened_while_the_compositor_did_not_answer_is_opened_again(clock):
    class Silent(Desktop):
        def clients(self):
            raise TimeoutError("did not answer")

    desk = Silent()
    calls.open_call(WEBEX, desk, desk.spawn)
    clock[0] += 600
    desk = Desktop(clients=[window(WEBEX)])                          # which windows were there before is not known
    assert calls.open_call(WEBEX, desk, desk.spawn) == "opened"


def test_the_call_does_not_carry_hyprlands_workspace_token(monkeypatch):
    # The first window of what is started with it opens on the workspace that showed then (test_hypr.py).
    monkeypatch.setenv("HL_INITIAL_WORKSPACE_TOKEN", "a-made-up-token")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    desk = Desktop()
    calls.open_call(MEET, desk, desk.spawn)
    assert "HL_INITIAL_WORKSPACE_TOKEN" not in desk.kw["env"] and desk.kw["env"]["WAYLAND_DISPLAY"] == "wayland-1"


@pytest.mark.parametrize("trouble", ["hung", "refuses", "nonsense", "no monitors", "not there"])
def test_a_call_opens_whatever_the_compositor_does(trouble):
    class Trouble(Desktop):
        available = trouble != "not there"

        def request(self, command, timeout=10):
            if trouble in ("hung", "not there"):
                raise TimeoutError("did not answer")
            return {"nonsense": "unknown request", "no monitors": "[]"}.get(trouble) or super().request(command)

        def dispatch(self, lua):
            raise RuntimeError("hyprctl dispatch: no")

    desk = Trouble(showing="special:browser")
    assert calls.open_call(MEET, desk, desk.spawn) == "opened" and desk.done == [browser.app_command(MEET)]


def test_without_hyprland_it_opens_all_the_same():
    desk = Desktop()
    assert calls.open_call(MEET, spawn=desk.spawn) == "opened"      # no HYPRLAND_INSTANCE_SIGNATURE in the test
    assert desk.done == [browser.app_command(MEET)]


def test_pressing_join_twice_opens_one_window(clock):
    desk = Desktop()
    assert [calls.open_call(MEET, desk, desk.spawn) for _ in range(2)] == ["opened", "opened"]
    assert len(desk.done) == 1                   # its window is not there to be found yet
    calls.open_call(JITSI, desk, desk.spawn)     # another call is another call
    assert len(desk.done) == 2
    clock[0] += calls.AGAIN_S + 0.1              # closed again, or it never came: a press is a press
    calls.open_call(JITSI, desk, desk.spawn)
    assert len(desk.done) == 3


def test_without_a_browser_it_says_so_without_the_address(monkeypatch):
    def missing(cmd, **kw):
        raise FileNotFoundError(2, "No such file or directory", cmd[-1])
    with pytest.raises(RuntimeError) as e:
        calls.open_call(ZOOM, Desktop(), missing)
    assert str(e.value) == "chromium would not start" and e.value.__cause__ is None
    monkeypatch.setattr(calls.shutil, "which", lambda name: None)
    desk = Desktop()
    with pytest.raises(RuntimeError, match="^chromium is not installed$"):
        calls.open_call(ZOOM, desk, desk.spawn)      # nor does the start that failed count as one that is on its way
    assert desk.done == []


# -- the pointer --

class Call:
    """The browser service over the stand-in browser, and a call's window in it."""

    def __init__(self):
        self.chrome = FakeChrome().start()
        self.runner = ServiceThread(service.Service(devtools=browser.DevTools(port=self.chrome.port),
                                                    connect=FakeConnect())).start()
        self.pressed = []

    def page(self, url, *words) -> FakePage:
        return FakePage(url, "Call", " ".join(words),
                        elements=[FakeElement(w, on_press=lambda tab, w=w: self.pressed.append(w)) for w in words])

    def open(self, url, *words) -> str:
        return self.chrome.add_tab(self.page(url, *words))

    def label(self, tab) -> str | None:
        return (self.chrome.overlay(tab) or {}).get("label")

    def close(self):
        self.runner.stop()
        self.chrome.stop()


@pytest.fixture
def call(home, monkeypatch):
    monkeypatch.setattr(calls, "LOOK_S", 0.05)
    env = Call()
    yield env
    env.close()


class Pointing:
    """`point_at_join` in a thread, as agentd runs it."""

    def __init__(self, *args, **kw):
        self.result = None
        self.thread = threading.Thread(target=self._run, args=args, kwargs=kw, daemon=True)
        self.thread.start()

    def _run(self, *args, **kw):
        self.result = calls.point_at_join(*args, **kw)

    def done(self, seconds=10):
        self.thread.join(seconds)
        assert not self.thread.is_alive()
        return self.result


@pytest.mark.parametrize("url,service_,words", [
    (MEET, "meet", "Join now"), (MEET, "meet", "Ask to join"), (TEAMS, "teams", "Join now"),
    ("https://acme.zoom.us/wc/9123456789/join", "zoom", "Join"), (WEBEX, "webex", "Join meeting"),
    (JITSI, "jitsi", "Join meeting")])
def test_it_points_at_the_calls_own_button_and_never_presses(call, url, service_, words):
    other = call.open("https://example.com/", "Join now", "Join meeting", "Join")
    tab = call.open(url, "Turn off microphone", words)
    assert calls.point_at_join(url, service_, wait=5) is True
    assert call.label(tab) == f"Yours: {words}" and call.label(other) is None and call.pressed == []


def test_it_waits_for_the_page_and_for_its_button(call):
    pointing = Pointing(MEET, "meet", wait=10)
    time.sleep(0.15)
    tab = call.open(MEET, "Getting ready")
    time.sleep(0.15)
    assert pointing.result is None and call.label(tab) is None
    call.chrome.navigate(tab, call.page(MEET + "?authuser=0", "Join now"))
    assert pointing.done() is True and call.label(tab) == "Yours: Join now"


def test_teams_first_the_step_before_and_then_the_button_that_joins(call):
    launcher = "https://teams.microsoft.com/dl/launcher/launcher.html?url=%2F_%23%2Fl%2Fmeetup-join%2F" \
               "19%253ameeting_YWJj%2540thread.v2%2F0&type=meetup-join"
    call.open("https://teams.microsoft.com/v2/", "Join now")            # another page of Teams is not this call
    tab = call.open(launcher, "Continue on this browser", "Join on the Teams app")
    pointing = Pointing(TEAMS, "teams", wait=10)
    until(lambda: call.label(tab) == "Yours: Continue on this browser", what="the first pointer")
    call.chrome.navigate(tab, call.page("https://teams.microsoft.com/v2/?meeting=1", "Mute", "Join now"))
    assert pointing.done() is True and call.label(tab) == "Yours: Join now" and call.pressed == []


def test_zoom_the_word_join_is_only_the_button_on_the_page_for_browsers(call):
    tab = call.open(ZOOM, "Join a meeting", "Join from your browser")
    pointing = Pointing(ZOOM, "zoom", wait=10)
    until(lambda: call.label(tab) == "Yours: Join from your browser", what="the first pointer")
    call.chrome.navigate(tab, call.page("https://app.zoom.us/wc/9123456789/join", "Join"))
    assert pointing.done() is True and call.label(tab) == "Yours: Join"


def test_a_pointer_that_is_there_is_not_drawn_again(call, monkeypatch):
    monkeypatch.setattr(calls, "POINTER_S", 0.6)                          # as long as the person has to press it
    call.open(TEAMS, "Continue on this browser")
    assert calls.point_at_join(TEAMS, "teams", wait=0.6) is True          # the step before is something too
    assert sum(1 for _, js in call.chrome.evaluated if '"ttl"' in js) == 1


def test_the_window_being_closed_ends_it(call):
    tab = call.open(MEET, "Getting ready")
    pointing = Pointing(MEET, "meet", wait=20)
    until(lambda: call.chrome.evaluated, what="its first look")
    call.chrome.close_tab(tab)
    started = time.monotonic()
    assert pointing.done() is False and time.monotonic() - started < 3


def test_a_page_with_other_words_is_left_alone_when_the_time_is_up(call):
    tab = call.open(MEET, "Rejoindre maintenant")
    started = time.monotonic()
    assert calls.point_at_join(MEET, "meet", wait=0.4) is False
    assert 0.3 < time.monotonic() - started < 3 and call.label(tab) is None
    assert calls.JOIN_WAIT_S <= 25


class Client:
    """A browser service whose client answers what a test says."""

    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def request(self, op, timeout=None, **args):
        self.asked.append((op, timeout))
        return self.answer(op, args)


def failing(exc):
    def answer(op, args):
        raise exc
    return answer


@pytest.mark.parametrize("answer", [
    failing(browserd.BrowserdUnavailable("no socket")), failing(browserd.BrowserdError("No page is open.", "no_tab")),
    failing(ZeroDivisionError()), lambda op, args: None, lambda op, args: {"tabs": "none"},
    lambda op, args: {"tabs": [None, {"id": 4}, {"id": "T1"}, {"id": "T2", "url": 9}]}],
    ids=["not running", "says no", "breaks", "nothing", "no list", "no tabs"])
def test_it_never_raises_and_ends_in_its_time(answer, monkeypatch):
    monkeypatch.setattr(calls, "LOOK_S", 0.05)
    client = Client(answer)
    started = time.monotonic()
    assert calls.point_at_join(MEET, "meet", browserd=client, wait=0.3) is False
    assert time.monotonic() - started < 2 and len(client.asked) > 1
    assert all(0 < timeout <= calls.CALL_S for _, timeout in client.asked)


def test_a_service_it_has_no_words_for_is_not_looked_at():
    client = Client(lambda op, args: {})
    assert calls.point_at_join("https://example.com/", "something", browserd=client, wait=5) is False
    assert client.asked == []
    assert calls.point_at_join(None, None, browserd=client, wait=5) is False
    assert calls.point_at_join("https://[", "meet", browserd=client, wait=0.2) is False


class Browser:
    """The browser service by a clock: `tabs(seconds)` says which tabs are open so long after the call was opened, as
    {id: (address, the words on its page)}."""

    def __init__(self, clock, tabs):
        self.clock, self.began, self.tabs, self.points = clock, clock[0], tabs, []

    def request(self, op, timeout=None, **args):
        now = self.clock[0] - self.began
        tabs = self.tabs(now)
        if op == "tabs":
            return {"tabs": [{"id": tab, "url": url} for tab, (url, _) in tabs.items()]}
        there = args["tab"] in tabs and args["text"] in tabs[args["tab"]][1]
        if op == "point" and there:
            self.points.append((round(now), args["tab"], args["label"]))
        return {"found": there, "pointed": there}


def test_on_a_page_that_is_not_the_services_own_nothing_is_pointed_at(clock):
    for address in ("https://example.com/join", "http://meet.google.com/abc-defg-hij",
                    "https://meet.google.com.example.com/abc-defg-hij", "https://meet.google.com@example.com/"):
        moved = Browser(clock, lambda now, address=address: {
            "T1": (MEET if now < 1 else address, () if now < 1 else ("Join now", "Ask to join"))})
        assert calls.point_at_join(MEET, "meet", browserd=moved) is False and moved.points == []


def test_a_sign_in_on_the_way_is_passed_over_in_silence_and_the_call_after_it_is_pointed_at(clock):
    signin = "https://accounts.example.com/signin?continue=https%3A%2F%2Fmeet.google.com%2Fabc-defg-hij"
    tabs = Browser(clock, lambda now: {"T1": (signin, ("Join now",)) if now < 20 else (MEET, ("Join now",))})
    assert calls.point_at_join(MEET, "meet", browserd=tabs) is True
    assert tabs.points == [(20, "T1", "Yours: Join now")]


def test_a_services_own_hosts_are_those_of_its_calls_and_the_one_it_moves_on_to():
    own = [(MEET, "meet"), ("https://teams.microsoft.com/v2/", "teams"), ("https://teams.live.com/light", "teams"),
           ("https://teams.cloud.microsoft/", "teams"), ("https://app.zoom.us/wc/1/join", "zoom"),
           ("https://web.webex.com/meet/0a1b", "webex"), (JITSI, "jitsi")]
    for url, service_ in own:
        assert calls._own_page(service_, url)
        assert not any(calls._own_page(other, url) for other in calls.TITLES if other != service_)
    assert not calls._own_page("meet", "") and not calls._own_page("meet", None)


def test_the_persons_own_press_on_the_first_page_does_not_use_up_the_time_for_the_next(clock):
    def teams(now, pressed=40, drawn=62):
        if now < 6:
            return {"T1": (TEAMS, ())}
        if now < pressed:
            return {"T1": (TEAMS, ("Continue on this browser",))}
        return {"T1": ("https://teams.microsoft.com/v2/", ("Join now",) if now >= drawn else ())}

    tabs = Browser(clock, teams)
    assert calls.point_at_join(TEAMS, "teams", browserd=tabs) is True
    assert tabs.points == [(6, "T1", "Yours: Continue on this browser"), (62, "T1", "Yours: Join now")]


def test_it_stops_looking_when_the_first_page_is_left_as_it_is(clock):
    tabs = Browser(clock, lambda now: {"T1": (TEAMS, ("Continue on this browser",))})
    began = clock[0]
    assert calls.point_at_join(TEAMS, "teams", browserd=tabs) is True and len(tabs.points) == 1
    assert calls.POINTER_S - 1 < clock[0] - began <= calls.POINTER_S + 1


def test_a_page_whose_address_goes_on_changing_is_not_followed_for_ever(clock):
    tabs = Browser(clock, lambda now: {"T1": (f"{MEET}?at={now}", ())})
    began = clock[0]
    assert calls.point_at_join(MEET, "meet", browserd=tabs) is False
    assert calls.LIMIT_S - 1 < clock[0] - began <= calls.LIMIT_S <= 200


def test_a_tab_that_was_at_the_address_before_is_not_taken_for_the_calls_window(clock):
    page = (MEET, ("Join now",))
    both = Browser(clock, lambda now: {"T1": page, "T2": page} if now >= 1 else {"T1": page})
    assert calls.point_at_join(MEET, "meet", frozenset({"T1"}), browserd=both) is True
    assert both.points == [(1, "T2", "Yours: Join now")]
    alone = Browser(clock, lambda now: {"T1": page})                         # the call came in that tab after all
    assert calls.point_at_join(MEET, "meet", before={"T1"}, browserd=alone) is True
    assert alone.points == [(calls.OLD_TABS_S, "T1", "Yours: Join now")]


def test_the_tabs_that_are_open_are_asked_of_the_browser_service(call):
    assert calls.open_tabs() == frozenset()
    tabs = {call.open(MEET, "Join now"), call.open("https://example.com/")}
    assert calls.open_tabs() == tabs


@pytest.mark.parametrize("answer", [
    failing(browserd.BrowserdUnavailable("no socket")), failing(browserd.BrowserdError("not running", "no_browser")),
    failing(ZeroDivisionError()), lambda op, args: None, lambda op, args: {"tabs": 5},
    lambda op, args: {"tabs": [None, {}]}],
    ids=["not running", "says no", "breaks", "nothing", "no list", "no tabs"])
def test_no_answer_about_the_tabs_is_no_tabs_and_takes_no_time(answer, monkeypatch):
    client = Client(answer)
    monkeypatch.setattr(browserd, "request", client.request)
    assert calls.open_tabs() == frozenset() and client.asked == [("tabs", 0.5)]


def test_without_the_browser_service_nothing_is_pointed_at_and_nobody_waits_long(home, monkeypatch):
    monkeypatch.setattr(calls, "LOOK_S", 0.05)
    started = time.monotonic()
    assert calls.point_at_join(MEET, "meet", wait=0.2) is False and time.monotonic() - started < 2


def test_every_service_that_is_a_call_has_words_to_point_at():
    assert set(calls._BUTTONS) == set(calls.TITLES)
    for buttons in calls._BUTTONS.values():
        assert buttons[0][1] is True                                    # the one that joins comes first
        assert all(len(f"Yours: {words}") <= service.MAX_LABEL for words, _, _ in buttons)


def test_real_the_pointer_is_drawn_in_a_calls_page_in_a_real_browser(home, monkeypatch):
    proc = chromium.Chromium()
    try:
        proc.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    html = "<!doctype html><title>Call</title><button>Mute</button><button onclick='window.joined=1'>Join now</button>"
    pages = chromium.Pages(lambda path, query: (200, html))
    # The page is served here, without a certificate; which pages are a service's own has its own tests.
    monkeypatch.setattr(calls, "_own_page", lambda service_, url: service_ == "meet" and url.startswith(pages.base))
    runner = ServiceThread(service.Service(devtools=proc.devtools, connect=FakeConnect())).start()
    cdp = None
    try:
        url = f"{pages.base}/abc-defg-hij"
        proc.devtools.new_tab(url + "?authuser=0")
        assert calls.point_at_join(url, "meet", wait=15) is True
        cdp = chromium.Cdp(next(t for t in proc.devtools.tabs() if t["url"].startswith(url))["webSocketDebuggerUrl"])
        pointed = cdp.evaluate(POINTED)
        assert pointed["label"] == "Yours: Join now" and pointed["visible"] == "visible"
        assert cdp.evaluate("typeof window.joined") == "undefined"      # it was not pressed
    finally:
        if cdp is not None:
            cdp.close()
        runner.stop()
        pages.stop()
        proc.stop()
