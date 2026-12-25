"""The browser panel's DevTools client against a stand-in for Chromium's debugging port.

The stand-in parses /json/new the way Chromium does (checked in devtools_http_handler.cc and
live on 2026-09-27): PUT only, the query cut at its first "&", then unescaped.
"""

import http.server
import json
import threading
import urllib.parse

import pytest

from bombadil import browser


class Chromium(http.server.BaseHTTPRequestHandler):
    tabs: list[dict] = []

    def log_message(self, *a):
        pass

    def _reply(self, status, body):
        data = (body if isinstance(body, str) else json.dumps(body)).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/json/version":
            return self._reply(200, {"Browser": "Chromium/153"})
        if path == "/json/list":
            return self._reply(200, self.tabs)
        if path == "/json/new":
            return self._reply(405, "Using unsafe HTTP verb GET to invoke /json/new. This action supports only PUT verb.")
        if path.startswith("/json/close/"):
            self.tabs[:] = [t for t in self.tabs if t["id"] != path.rsplit("/", 1)[1]]
            return self._reply(200, "Target is closing")
        if path.startswith("/json/activate/"):
            return self._reply(200, "Target activated")
        self._reply(404, "")

    def do_PUT(self):
        path, _, query = self.path.partition("?")
        if path != "/json/new":
            return self.do_GET()
        url = urllib.parse.unquote(query.split("&")[0])
        tab = {"id": f"T{len(self.tabs) + 1}", "type": "page", "url": url, "title": ""}
        self.tabs.insert(0, tab)
        self._reply(200, tab)


@pytest.fixture
def devtools():
    Chromium.tabs = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Chromium)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield browser.DevTools(port=server.server_port)
    server.shutdown()


class NoHyprland:
    available = False


SIGNIN = ("https://claude.com/cai/oauth/authorize?code=true&client_id=9d1c250a-e61b-44d9-88ed-5944d1962f5e"
          "&response_type=code&redirect_uri=http%3A%2F%2Flocalhost%3A44241%2Fcallback&scope=user%3Ainference"
          "&state=G85xIrldESHXAlDvUTWVQPrEjnVEtE0bIWkEtFWzXUs#frag")


CALL = "https://meet.google.com/abc-defg-hij"


def test_a_sign_in_page_opens_whole_in_a_new_tab(devtools):
    assert devtools.up
    tab = browser.open_url(SIGNIN, hyprland=NoHyprland(), devtools=devtools)
    assert tab["url"] == SIGNIN   # not cut at its first "&"
    assert [t["url"] for t in devtools.tabs()] == [SIGNIN]


def test_the_last_tab_is_swapped_for_a_blank_one_never_closed(devtools):
    panel = browser.Panel(hyprland=NoHyprland(), devtools=devtools)
    first = panel.open("https://example.com/a")
    second = panel.open("https://example.com/b")
    panel.close_tab(second["id"])
    assert [t["id"] for t in panel.tabs()] == [first["id"]]   # another tab is left as it was
    panel.close_tab(first["id"])   # closing it would quit Chromium: a blank tab takes its place
    assert [t["url"] for t in panel.tabs()] == ["about:blank"]


def test_a_tab_that_is_gone_already_is_not_replaced_by_a_blank_one(devtools):
    panel = browser.Panel(hyprland=NoHyprland(), devtools=devtools)
    only = panel.open("https://example.com/a")
    panel.close_tab("Tclosed-by-the-person")
    assert [t["id"] for t in panel.tabs()] == [only["id"]]


def test_the_last_tab_stays_when_the_browser_will_not_open_the_blank_one(devtools, monkeypatch):
    panel = browser.Panel(hyprland=NoHyprland(), devtools=devtools)
    only = panel.open("https://example.com/a")

    def refuse(url):
        raise OSError("500")
    monkeypatch.setattr(devtools, "new_tab", refuse)
    panel.close_tab(only["id"])   # closing it with nothing to replace it would quit the browser
    assert [t["id"] for t in panel.tabs()] == [only["id"]]


def test_a_browser_that_is_not_running_has_no_tabs(monkeypatch):
    monkeypatch.setattr(browser, "running", lambda: False)
    panel = browser.Panel(hyprland=NoHyprland(), devtools=browser.DevTools(port=9))
    assert not panel.devtools.up and panel.tabs() == []
    monkeypatch.setattr(browser, "running", lambda: True)   # starting: its port is not up yet
    assert panel.tabs() is None


def test_the_command_keeps_its_own_profile_and_no_first_run(home):
    cmd = browser.command()
    assert f"--user-data-dir={browser.profile_dir()}" in cmd and "--no-first-run" in cmd
    assert "--class=bombadil-browser" in cmd and "--remote-debugging-port=9222" in cmd


class Hyprland:
    """Records the panel sliding in (True) and out (False)."""
    available = True

    def __init__(self, on_show=None):
        self.calls = []
        self.on_show = on_show

    def panel(self, name, show, wait=None, launch=True):
        self.calls.append(show)
        self.launched = launch
        if show and self.on_show:
            self.on_show()


def test_a_browser_that_runs_but_never_answers_is_an_error_not_a_quiet_success(monkeypatch):
    monkeypatch.setattr(browser, "running", lambda: True)
    with pytest.raises(RuntimeError, match="still starting"):
        browser.open_url(SIGNIN, hyprland=NoHyprland(), devtools=browser.DevTools(port=9), wait=0.3)


def test_a_browser_that_will_not_make_the_tab_is_an_error(devtools, monkeypatch):
    def refuse(url):
        raise OSError("500")
    monkeypatch.setattr(devtools, "new_tab", refuse)
    with pytest.raises(RuntimeError, match="would not open"):
        browser.open_url(SIGNIN, hyprland=NoHyprland(), devtools=devtools)


def test_a_browser_that_closes_as_it_starts_is_an_error(monkeypatch):
    monkeypatch.setattr(browser, "running", lambda: False)
    monkeypatch.setattr(browser.shutil, "which", lambda b: "/usr/bin/chromium")
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    clock = iter(x * 0.6 for x in range(1, 200))
    monkeypatch.setattr(browser.time, "monotonic", lambda: next(clock))
    with pytest.raises(RuntimeError, match="closed as it started"):
        browser.open_url(SIGNIN, hyprland=NoHyprland(), devtools=browser.DevTools(port=9),
                         spawn=lambda *a, **k: None, wait=20)


@pytest.mark.parametrize("listed, got", [
    ([CALL], None),                                                  # the page itself is still to come
    ([CALL, "https://login.example.com/form"], 1),                   # it was sent on at once
    ([CALL, SIGNIN], 1), (["https://x.test/", SIGNIN], 1), (["https://x.test/"], 0),
    (["https://teams.microsoft.com/dl/launcher/launcher.html?type=meet", "https://login.example.com/form"], 1),
])
@pytest.mark.parametrize("slow", [0, 4.0])
def test_a_call_joined_while_the_browser_starts_is_not_the_page_that_was_asked_for(monkeypatch, listed, got, slow):
    monkeypatch.setattr(browser, "running", lambda: False)
    monkeypatch.setattr(browser.shutil, "which", lambda b: "/usr/bin/chromium")
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    monkeypatch.setattr(browser, "running", lambda: started)
    clock = iter(x * 0.1 for x in range(1, 2000))
    monkeypatch.setattr(browser.time, "monotonic", lambda: next(clock))
    started, looks = False, []

    class Starting:
        up = False

        def tabs(self):
            if browser.time.monotonic() < slow:
                raise ConnectionRefusedError("its port is not there yet")
            looks.append(1)
            urls = listed if len(looks) < 4 else [*listed, SIGNIN]
            return [{"id": f"T{i}", "type": "page", "url": u} for i, u in enumerate(urls)]

        def activate(self, tab_id):
            pass

    def spawn(*a, **k):
        nonlocal started
        started = True
    tab = browser.open_url(SIGNIN, hyprland=NoHyprland(), devtools=Starting(), spawn=spawn, wait=20)
    assert tab["id"] == f"T{1 if got is None else got}"


@pytest.mark.parametrize("called_off", [False, True])
def test_a_page_of_a_calls_service_that_is_listed_last_of_all_is_still_the_page(monkeypatch, called_off):
    """The wait ends before the seconds do in which another page could come."""
    monkeypatch.setattr(browser.shutil, "which", lambda b: "/usr/bin/chromium")
    monkeypatch.setattr(browser.time, "sleep", lambda s: None)
    monkeypatch.setattr(browser, "running", lambda: bool(spawned))
    clock = iter(x * 0.1 for x in range(1, 2000))
    monkeypatch.setattr(browser.time, "monotonic", lambda: next(clock))
    spawned, closed, off = [], [], threading.Event()
    monkeypatch.setattr(browser, "close_spare_tab", lambda devtools, tab: closed.append(tab))

    class Starting:
        up = False

        def tabs(self):
            if browser.time.monotonic() < 18:
                raise ConnectionRefusedError("its port is not there yet")
            if called_off:
                off.set()
            return [{"id": "T1", "type": "page", "url": "https://zoom.us/j/123?pwd=x#success"}]
    tab = browser.open_url("https://zoom.us/j/123?pwd=x", hyprland=NoHyprland(), devtools=Starting(),
                           spawn=lambda *a, **k: spawned.append(a), wait=20, abandon=off)
    assert (tab, closed) == ((None, []) if called_off else ({"id": "T1", "type": "page", "url": "https://zoom.us/j/123?pwd=x#success"}, []))


def test_a_page_nobody_wants_any_more_never_slides_the_panel_in(devtools, monkeypatch):
    Chromium.tabs = [{"id": "Tother", "type": "page", "url": "about:blank", "title": ""}]
    abandon = threading.Event()
    orig = devtools.new_tab

    def slow_new_tab(url):   # the sign-in is called off while the tab is being made
        tab = orig(url)
        abandon.set()
        return tab
    monkeypatch.setattr(devtools, "new_tab", slow_new_tab)
    hypr = Hyprland()
    assert browser.open_url(SIGNIN, hyprland=hypr, devtools=devtools, abandon=abandon) is None
    assert hypr.calls == []                                       # it never slid in
    assert [t["id"] for t in devtools.tabs()] == ["Tother"]       # and its tab went again


def test_a_panel_that_slid_in_as_the_sign_in_was_called_off_slides_out_again(devtools):
    Chromium.tabs = [{"id": "Tother", "type": "page", "url": "about:blank", "title": ""}]
    abandon = threading.Event()
    hypr = Hyprland(on_show=abandon.set)
    browser.open_url(SIGNIN, hyprland=hypr, devtools=devtools, abandon=abandon)
    assert hypr.calls == [True, False]
    assert [t["id"] for t in devtools.tabs()] == ["Tother"]


def test_a_page_that_has_its_tab_only_waits_for_the_window(devtools):
    hypr = Hyprland()
    assert browser.open_url("https://example.com/a", hyprland=hypr, devtools=devtools)["id"] == "T1"
    assert hypr.calls == [True] and hypr.launched is False


def test_a_page_whose_tab_is_not_known_leaves_starting_the_browser_to_the_panel(monkeypatch):
    monkeypatch.setattr(browser, "running", lambda: False)
    monkeypatch.setattr(browser.shutil, "which", lambda b: "/usr/bin/chromium")
    hypr = Hyprland()
    assert browser.open_url("https://example.com/a", hyprland=hypr, devtools=browser.DevTools(port=9),
                            spawn=lambda *a, **k: None, wait=0.1) is None       # its port never came up
    assert hypr.calls == [True] and hypr.launched is True


def test_a_called_off_sign_in_does_not_even_start_opening(devtools):
    abandon = threading.Event()
    abandon.set()
    assert browser.open_url(SIGNIN, hyprland=NoHyprland(), devtools=devtools, abandon=abandon) is None
    assert devtools.tabs() == []


# -- a window of its own (a video call: calls.py) --

@pytest.mark.parametrize("url,name", [      # what Chromium called its windows under Wayland on 2026-12-25
    ("https://meet.google.com/abc-defg-hij", "chrome-meet.google.com__abc-defg-hij-Default"),
    ("https://meet.google.com/abc-defg-hij/", "chrome-meet.google.com__abc-defg-hij_-Default"),
    ("https://Meet.Google.com:443/abc-defg-hij?authuser=1", "chrome-meet.google.com__abc-defg-hij-Default"),
    ("https://teams.microsoft.com/l/meetup-join/19%3ameeting_YWJj%40thread.v2/0?context=%7b%7d",
     "chrome-teams.microsoft.com__l_meetup-join_19%3ameeting_YWJj%40thread.v2_0-Default"),
    ("https://teams.microsoft.com/l/meetup-join/19:meeting_x@thread.v2/0",
     "chrome-teams.microsoft.com__l_meetup-join_19_meeting_x@thread.v2_0-Default"),
    ("https://acme.webex.com/acme/j.php?MTID=m0a1b2", "chrome-acme.webex.com__acme_j.php-Default"),
    ("https://meet.jit.si/Acme~Design_Review.v2", "chrome-meet.jit.si__Acme~Design_Review.v2-Default"),
    ("https://meet.jit.si/a*b(c)", "chrome-meet.jit.si__a_b(c)-Default"),
    ("https://meet.jit.si/Room%22x", "chrome-meet.jit.si__Room%22x-Default")])
def test_the_name_of_a_window_that_shows_one_page(url, name):
    assert browser.app_class(url) == name


def test_one_page_in_a_window_is_the_panels_browser_with_its_profile_and_port(home):
    url = "https://acme.zoom.us/j/9123456789?pwd=a%20b&x=[1]#frag"
    cmd = browser.app_command(url)
    assert cmd == [*browser.command(), f"--app={url}"]           # an address is passed on as it is
    escaped = browser.app_command("https://meet.jit.si/Réunion d'équipe")[-1]
    assert escaped == "--app=https://meet.jit.si/R%C3%A9union%20d'%C3%A9quipe" and escaped.isascii()
    assert browser.app_class("https://meet.jit.si/Réunion") == "chrome-meet.jit.si__R%C3%A9union-Default"
