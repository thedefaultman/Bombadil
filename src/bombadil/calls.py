"""Video calls: which links are one, what the person calls the service, and opening one in a window of its own with
Bombadil's pointer on the call's own button (docs/CALENDAR.md, "Parts").

Anyone can invite the person to a meeting, so the address in an invitation is somebody else's. Join is offered only
for an address on a service known here, by its host and its path, over https. Every other link is just a link: it
opens from the event's own page, where the person sees whose page it is.

A call does not open in the browser panel: a panel that slides away stops drawing, and what is shared from it freezes.
It is Chromium with `--app`, on the desktop, and three things about that window decide what `open_call` does:

- Hyprland opens a new window on a special workspace that is up, so whichever panel or drawer is showing is put away
  first, or the call would slide away with it.
- Its class is made of the address (browser.app_class), which is how a call that is open already is known and brought
  back instead of being opened a second time (on Webex, only the one that was opened last: `_window_of`).
- It is an ordinary page on the debugging port, so the browser service can point in it as in any page.

`point_at_join` never presses: joining is the person's. The words on each service's buttons are written from memory
and were not checked against the real pages. What it cannot find by its words it does not point at, and the call is
open all the same. Nor does it point at anything on a page that is not the service's own, wherever the call went.

`call_of` is also used where calendars are read (connect/), so what a window and a pointer need is imported when they
are asked for.
"""

import json
import os
import re
import shutil
import subprocess
import time
from urllib.parse import SplitResult, parse_qsl, unquote, urlsplit

MAX_URL = 2000
TITLES = {"meet": "Meet", "teams": "Teams", "zoom": "Zoom", "webex": "Webex", "jitsi": "Jitsi"}
_WEBEX = re.compile(r"(?:[a-z0-9-]+\.)+webex\.com")
# (service, its hosts, what the path has to look like, what the query has to name). The host is matched whole:
# "zoom.us.example.com" is not Zoom. The paths are those that open a meeting and no others. On the same hosts are pages
# that send whoever opens them on to any address (Meet's /linkredirect, Webex's url.php), and help pages an invitation
# names before its call.
_KNOWN = (
    ("meet", re.compile(r"meet\.google\.com"),
     re.compile(r"/(?:[a-z]{3}-[a-z]{4}-[a-z]{3}|lookup/[a-z0-9-]{3,})/?", re.IGNORECASE), ""),
    ("teams", re.compile(r"teams\.(?:microsoft|live)\.com"), re.compile(r"/(?:l/meetup-join|meet)/.+"), ""),
    ("zoom", re.compile(r"(?:[a-z0-9-]+\.)*zoom(?:\.us|gov\.com)"), re.compile(r"/(?:j|my|w|s|wc)/.+"), ""),
    ("webex", _WEBEX, re.compile(r"/(?:meet|join)/[^/]+/?|/wbxmjs/joinservice/.+"
                                 r"|/webappng/sites/[^/]+/(?:meeting|webinar)/.+"), ""),
    ("webex", _WEBEX, re.compile(r"/[^/]+/(?:(?:k2/)?j|onstage/g)\.php"), "MTID"),
    ("jitsi", re.compile(r"meet\.jit\.si"), re.compile(r"/.+"), ""),
)
_LINK = re.compile(r"https://[^\s<>\"'\\^`{|}]{4," + str(MAX_URL) + "}")
_AFTER = ".,;:!?)]*"        # what a text puts right behind a link and is no part of it


def _https(url) -> SplitResult | None:
    """An address in its parts when it is https, on the usual port and with no name before the host, else None."""
    try:
        parts = urlsplit(str(url or ""))
        plain = parts.scheme == "https" and parts.port in (None, 443) and "@" not in parts.netloc
    except ValueError:
        return None
    return parts if plain else None


def _leads_elsewhere(path: str) -> bool:
    """Would a browser open another page than the path says? It works "/j/../anything" out before it asks for it, with
    the dots escaped too, and takes a backslash for a slash."""
    plain = unquote(path)
    return "\\" in plain or any(part in (".", "..") for part in plain.split("/"))


def call_of(url) -> dict | None:
    """{"service", "url"} when `url` is a call on a service known here, else None."""
    if not isinstance(url, str) or len(url) > MAX_URL or not url.isprintable() or re.search(r"\s", url):
        return None
    parts = _https(url)
    if parts is None or _leads_elsewhere(parts.path):
        return None
    for service, hosts, paths, named in _KNOWN:
        if hosts.fullmatch(parts.hostname or "") and paths.fullmatch(parts.path) \
                and (not named or dict(parse_qsl(parts.query)).get(named)):
            return {"service": service, "url": url}
    return None


def in_a_call(url) -> bool:
    """Is this a page of a call: its link, or a page of the service's own that the link went on to?"""
    return call_of(url) is not None or any(_own_page(known[0], url) for known in _KNOWN)


def find_call(*texts) -> dict | None:
    """The first call named in any of `texts` (a place, an invitation's notes)."""
    for text in texts:
        for match in _LINK.finditer(text if isinstance(text, str) else ""):
            link, bare = match.group(0).rstrip(_AFTER), match.group(0).rstrip(_AFTER + "_")
            # A passcode can end in "_". It is the text's own when one stands before the link too ("_link_"), or when
            # there is no call with it.
            before = text[max(0, match.start() - 8):match.start()].rstrip("*([")
            found = call_of(bare if before.endswith("_") else link) or call_of(bare)
            if found:
                return found
    return None


def title(service) -> str:
    return TITLES.get(service, "Call")


# -- a window of its own --

_ADDRESS = re.compile(r"0x[0-9a-fA-F]{1,32}")
_SPECIAL = re.compile(r"special:([A-Za-z0-9_-]{1,64})")
AGAIN_S = 3.0             # for this long after a call was opened its window is not there to be found yet
# By the class of a window: the call it was opened for last, when, and the addresses of the windows of that class there
# were already, None when the compositor did not say.
_started: dict[str, tuple[str, float, frozenset[str] | None]] = {}


class WillNotOpen(RuntimeError):
    """Why a call does not open, in words a person may read: the address is not in them."""


def open_call(url: str, hyprland=None, spawn=subprocess.Popen) -> str:
    """Open a call in a window of its own, or bring back the one it is open in: "opened" or "brought back". Blocking,
    for a moment. Raises WillNotOpen when it is not a call or there is no browser to open it, in words that do not
    repeat the address. A compositor that does not answer is no reason not to open it."""
    from . import browser, hypr

    if call_of(url) is None:
        raise WillNotOpen("that is not a call")
    hyprland = hyprland or hypr.Hyprland()
    name, others = browser.app_class(url), None
    if hyprland.available:
        try:
            windows = [c for c in hyprland.clients()
                       if c.get("class") == name and _ADDRESS.fullmatch(str(c.get("address")))]
            others = frozenset(c["address"] for c in windows)
            window = _window_of(url, windows)
            _clear_the_desktop(hyprland, window)
            if window is not None:
                hyprland.dispatch(f'hl.dsp.focus({{ window = "address:{window["address"]}" }})')
                return "brought back"
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            pass
    now = time.monotonic()
    last, when, _ = _started.get(name, ("", 0.0, None))
    if last == url and now - when < AGAIN_S:
        return "opened"       # a second click on Join, not a second window
    if shutil.which(browser.binary()) is None:
        raise WillNotOpen("chromium is not installed")
    # Hyprland opens the first window of what it started itself where that was started (hypr.Hyprland.open_terminal).
    env = {k: v for k, v in os.environ.items() if k != hypr.INITIAL_WORKSPACE_TOKEN}
    try:
        spawn(browser.app_command(url), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
              stderr=subprocess.DEVNULL, start_new_session=True, env=env)
    except OSError:
        raise WillNotOpen("chromium would not start") from None
    _started[name] = (url, now, others)
    return "opened"


def _window_of(url: str, windows: list[dict]) -> dict | None:
    """Which of the windows of its class this call is open in. The class does not have the address's query, which is
    where Webex names the meeting (`j.php?MTID=...`), so another meeting's window has the same one. There a window is
    this call's only when it is the call that was opened last, and the window the only one that came with it."""
    from . import browser

    if urlsplit(url).path.endswith(".php"):
        last, _, others = _started.get(browser.app_class(url), ("", 0.0, None))
        windows = [w for w in windows if last == url and others is not None and w["address"] not in others]
        return windows[0] if len(windows) == 1 else None
    return windows[0] if windows else None


def _clear_the_desktop(hyprland, window: dict | None) -> None:
    """Put away the special workspace showing on the monitor the person is at, unless `window` is on it. The others
    stay: a new window opens on that monitor, and the dispatcher would bring another's here instead."""
    monitors = json.loads(hyprland.request("j/monitors"))
    monitor = next((m for m in monitors if m.get("focused")), None) or {}
    showing = str((monitor.get("specialWorkspace") or {}).get("name") or "")
    name = _SPECIAL.fullmatch(showing)
    if name and showing != ((window or {}).get("workspace") or {}).get("name"):
        hyprland.dispatch(f'hl.dsp.workspace.toggle_special("{name.group(1)}")')


# -- the pointer --

JOIN_WAIT_S = 25.0       # how long a button is looked for, on each page the call goes on to
LIMIT_S = 180.0          # and on all of them together
LOOK_S = 0.5
CALL_S = 5.0             # one call to the browser service
POINTER_S = 60.0         # how long the pointer stays: the person looks at their camera first
OLD_TABS_S = 5.0         # for this long a tab that was open before the call is not taken for it

# What to press, per service: (the button's words, whether it is the one that joins, what the address of its page has in
# it). The one that joins comes first: once that is pointed at there is nothing more to point at. "Join" alone is on
# many of Zoom's pages, so it is only looked for on the one for browsers.
_BUTTONS = {
    "meet": (("Join now", True, ""), ("Ask to join", True, "")),
    "teams": (("Join now", True, ""), ("Continue on this browser", False, "")),
    "zoom": (("Join", True, "/wc/"), ("Join from your browser", False, "")),
    "webex": (("Join meeting", True, ""), ("Join from this browser", False, ""),
              ("Join from your browser", False, "")),
    "jitsi": (("Join meeting", True, ""),),
}
# Where a service takes a call on to, beside the hosts its links are on. From memory, as the words are.
_MOVES_TO = {"teams": re.compile(r"teams\.cloud\.microsoft")}


def open_tabs(timeout: float = 0.5) -> frozenset[str]:
    """The ids of the tabs that are open now, to be asked for before `open_call` and given to `point_at_join`. None
    of them when the browser service does not answer in that time. Never raises. Blocking."""
    from .browserd import client as browserd

    try:
        return frozenset(t["id"] for t in _tabs(browserd.request("tabs", timeout)) or ())
    except Exception:  # noqa: BLE001 - only the pointer needs them, and the call is not to wait for it
        return frozenset()


def point_at_join(url: str, service: str, before=frozenset(), browserd=None, wait: float = JOIN_WAIT_S) -> bool:
    """Point at the call's own button in the window `open_call` opened: "Yours: Join now". It is looked for on each
    page the call goes on to for at most `wait` seconds, and in all for at most LIMIT_S. `before` are the tabs there
    were before the call was opened (`open_tabs`): one of them can be at the same address, and the call's own window
    takes a moment to come. True when something was pointed at. Never presses, never raises. Blocking."""
    if browserd is None:
        from .browserd import client as browserd
    try:
        return _Pointer(url, service, before, browserd, wait).go()
    except Exception:  # noqa: BLE001 - a courtesy: the call is open, and its button is there to be found
        return False


class _Pointer:
    def __init__(self, url: str, service: str, before, browserd, wait: float):
        self.browserd, self.service, self.wait = browserd, service, wait
        self.before = frozenset(before or ())
        self.began = time.monotonic()
        self.deadline = self.began + wait
        self.buttons = _BUTTONS.get(service, ())
        self.address = _place(url)
        self.key = _key(url)
        self.tab: str | None = None
        self.page = ""                              # the address the call's tab was at when it was last looked at
        self.on: tuple[str, str] | None = None      # the words pointed at, and the address of the page they are on

    def go(self) -> bool:
        while self.buttons and self._left() > 0:
            tab = self._find_tab()
            if tab is None and self.tab is not None:
                break                               # the window was closed
            if tab is not None and self._look(tab):
                break
            time.sleep(max(0.0, min(LOOK_S, self._left())))
        return self.on is not None

    def _left(self) -> float:
        return self.deadline - time.monotonic()

    def _go_on(self, seconds: float) -> None:
        """Look for this long from now, unless it is longer already or all the time there is runs out before."""
        self.deadline = max(self.deadline, min(time.monotonic() + seconds, self.began + LIMIT_S))

    def _ask(self, op: str, **args) -> dict:
        """One call to the browser service; {} for a no, which on a page that is still loading is not the last word."""
        try:
            got = self.browserd.request(op, max(0.1, min(CALL_S, self._left())), **args)
        except Exception:  # noqa: BLE001 - its own exceptions, or whatever a stand-in raises: look again
            return {}
        return got if isinstance(got, dict) else {}

    def _find_tab(self) -> dict | None:
        """The call's page. It keeps its id when it goes on to another address (a sign-in, Zoom's page for browsers),
        so once it was seen it is followed by that."""
        tabs = _tabs(self._ask("tabs"))
        if tabs is None:
            return {"id": self.tab, "url": ""} if self.tab else None
        if self.tab is not None:
            return next((t for t in tabs if t["id"] == self.tab), None)
        old = [t for t in tabs if t["id"] in self.before]
        tabs = [t for t in tabs if t["id"] not in self.before]
        if time.monotonic() - self.began >= OLD_TABS_S:
            tabs += old
        found = next((t for t in tabs if _place(t.get("url")) == self.address), None) \
            or next((t for t in tabs if self.key and self.key in _plain(t.get("url"))), None)
        self.tab = found["id"] if found else None
        return found

    def _look(self, tab: dict) -> bool:
        """Point at the button this page has, if it is not pointed at already. True when it is the one that joins.
        The window has no address bar, so "Yours" on a page is Bombadil's word for whose page it is: on one that is
        not the service's own nothing is pointed at, and the tab is followed on (a sign-in leads back to the call)."""
        url = str(tab.get("url") or "")
        if url and url != self.page:
            self.page = url
            self._go_on(self.wait)
        if not _own_page(self.service, url):
            return False
        for words, joins, part in self.buttons:
            if part not in url or self._ask("find", tab=tab["id"], text=words).get("found") is not True:
                continue
            if self.on != (words, url) and self._ask("point", tab=tab["id"], text=words, label=f"Yours: {words}",
                                                     ttl=POINTER_S).get("pointed") is True:
                self.on = (words, url)
                if not joins:
                    self._go_on(POINTER_S)          # the next page comes when the person has pressed this one
            return joins and self.on == (words, url)
        return False


def _tabs(got) -> list[dict] | None:
    """The tabs in what the browser service answered, None when that is no list of them."""
    tabs = got.get("tabs") if isinstance(got, dict) else None
    if not isinstance(tabs, list):
        return None
    return [t for t in tabs if isinstance(t, dict) and isinstance(t.get("id"), str)]


def _own_page(service: str, url) -> bool:
    """Is this address on one of the hosts the service's calls are on?"""
    parts = _https(url)
    hosts = [known[1] for known in _KNOWN if known[0] == service]
    if service in _MOVES_TO:
        hosts.append(_MOVES_TO[service])
    return parts is not None and any(host.fullmatch(parts.hostname or "") for host in hosts)


def _place(url) -> tuple[str, str]:
    """The host and the path of an address: where a call is, without what is said on the way in."""
    try:
        parts = urlsplit(str(url or ""))
        path = unquote(parts.path).rstrip("/")
        return (parts.hostname or "").lower(), f"{path}?{parts.query}" if path.endswith(".php") else path
    except ValueError:
        return "", ""


def _plain(url) -> str:
    """An address with nothing left escaped, however many times it was put inside another."""
    text = str(url or "")
    for _ in range(3):
        text = unquote(text)
    return text.lower()


def _key(url: str) -> str:
    """What names the meeting in its address: the longest part of the path with a digit or a dash in it, "" when no
    part is long enough to tell one meeting from another."""
    parts = [p for p in _plain(urlsplit(url).path).split("/") if len(p) >= 8 and re.search(r"[0-9-]", p)
             and p != "meetup-join"]
    return max(parts, key=len, default="")
