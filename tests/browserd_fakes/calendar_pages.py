"""Imitations of the two settings pages a calendar's private link is taken from, for the calendar setup recipe's tests,
in the two forms of slack_pages.py: HTML a real Chromium shows (`render`) and `FakePage`s the fake debugging port shows
(`fake`). Also the connection service as the recipe sees it (`CalendarConnect`), and a real browser's stage on a site
that is not Slack's.

`GoogleSite` tells the story as the recipe expects Google's to go: the settings with the person's calendars on the left,
a calendar's page with Integrate calendar, and there the public and the secret address in iCal format. `cover` puts
dots in place of the secret one until the eye is pressed ("dots"), or has it in a field that shows dots ("password");
`eye` is what the eye is called; `decoy` puts another button with the same word at the top of the page; `hidden` leaves
the secret address out (True for every calendar, or the names of those that hide it), `late` draws it a moment after the
rest, `open` has the whole section on the page from the start and `signin` asks for a sign-in first.

`OutlookSite`: a page with Share a calendar and Publish a calendar, where Publish, once a calendar and what may be seen
are chosen, shows an HTML and an ICS address. `published` are calendars that have one already, `hidden` leaves the
publishing out, `bare` the sharing as well.

Neither has been compared with the real pages. All names are invented, and every address is built here at run time.
"""

import html
import json
from urllib.parse import urlsplit

from bombadil.connect import client as connect_client

from . import fake_cdp
from .stage import ChromiumStage, until

STYLE = ("<style>body{font:16px system-ui,sans-serif;margin:24px}button{font:inherit;padding:8px 16px;margin:6px}"
         "input{font:inherit;padding:6px;width:620px}.gap{height:1200px}[hidden]{display:none}</style>")
DOTS = "\N{BULLET}" * 24
E = fake_cdp.FakeElement


def _page(title: str, body: str, script: str = "") -> str:
    return f"<!doctype html><html><head><meta charset=utf-8><title>{title}</title>{STYLE}</head><body>{body}" \
           f"<script>{script}</script></body></html>"


def _key(name: str) -> str:
    """Thirty-two hex digits that spell the calendar's name over and over: a key nobody could have been given."""
    return (name.encode().hex() * 16)[:32]


def google_link(name: str, kind: str = "") -> str:
    """The address of an invented Google calendar: its secret one, or with `kind` "public" the one for everybody."""
    key = "public" if kind == "public" else f"private-{_key(name)}"
    return f"https://calendar.google.com/calendar/ical/{name.lower()}%40group.acme.example/{key}/basic.ics"


def outlook_link(name: str, kind: str = "ics") -> str:
    return f"https://outlook.office365.com/owa/calendar/{_key(name)}@acme.example/{'feedf00d' * 8}/calendar.{kind}"


class _Site:
    base = home = ""

    # What ChromiumStage and FakeStage ask of a site.
    def creation_url(self, base: str) -> str:
        return base + self.home

    def fake(self, chrome: fake_cdp.FakeChrome) -> None:
        chrome.page_factory = lambda url: self.fake_page(chrome, urlsplit(url).path)

    def fake_page(self, chrome, path: str) -> fake_cdp.FakePage:
        raise NotImplementedError

    def fake_goto(self, chrome, tab_id: str, path: str) -> None:
        chrome.navigate(tab_id, self.fake_page(chrome, path))

    def fake_reload(self, chrome, tab_id: str) -> None:
        self.fake_goto(chrome, tab_id, urlsplit(chrome.page(tab_id).url).path)


class GoogleSite(_Site):
    base, home = "https://calendar.google.com", "/calendar/r/settings"
    calendars = ("Work", "Football")

    def __init__(self, cover: str = "", eye: str = "Show secret address", decoy: bool = False,
                 hidden: bool | tuple = False, late: bool = False, open: bool = False, signin: bool = False):
        self.cover, self.eye, self.decoy, self.late = cover, eye, decoy, late
        self.hidden = hidden if isinstance(hidden, tuple) else self.calendars if hidden else ()
        self.open, self.signin = open, signin

    def link(self, name: str = "Work") -> str:
        return google_link(name)

    def path(self, name: str) -> str:
        return f"/calendar/u/0/r/settings/calendar/{name.lower()}"

    # -- HTML, for a real browser --

    def render(self, path: str, query: str) -> tuple[int, str]:
        if path == "/calendar/r/settings":
            if self.signin:
                self.signin = False
                return 200, _page("Sign in", "<script>location.replace('/signin')</script>")
            return 200, self._general()
        if path == "/signin":
            return 200, _page("Sign in", "<h1>Sign in</h1><p>to continue to Google Calendar</p>"
                                         "<button onclick=\"location.href='/calendar/r/settings'\">Next</button>")
        if path == "/calendar/u/0/r/week":
            return 200, _page("Calendar", "<h1>October</h1><button>Create</button>")
        name = next((n for n in self.calendars if path == self.path(n)), None)
        return (200, self._calendar(name)) if name else (404, _page("Not found", "<h1>Not found</h1>"))

    def _nav(self) -> str:
        links = "".join(f"<a href=\"{self.path(n)}\">{n}</a><br>" for n in self.calendars)
        return f"<nav><button>General</button><br><button>Settings for my calendars</button><br>{links}</nav>"

    def _general(self) -> str:
        return _page("Settings", f"<h1>Settings</h1>{self._nav()}<h2>Language and region</h2>")

    def _calendar(self, name: str) -> str:
        secret = html.escape(google_link(name))
        shown, kind = (DOTS, "text") if self.cover == "dots" else (secret, self.cover or "text")
        eye = ("" if not self.cover else
               f"<button aria-label=\"{self.eye}\" onclick=\"var f=document.getElementById('secret');"
               f"f.type='text';f.value='{secret}'\">&#128065;</button>")
        row = (f"<p id=row {'hidden' if self.late else ''}><label>Secret address in iCal format "
               f"<input id=secret type={kind} readonly value=\"{shown}\"></label>{eye}</p>")
        row = "" if name in self.hidden else row
        late = "setTimeout(function(){document.getElementById('row').hidden=false}, 700)" if self.late else ""
        # The real page is a list of sections, longer than the window: only one of them is Integrate calendar.
        return _page(name, (
            f"<h1>{name}</h1>{self._nav()}{f'<button>{self.eye}</button>' if self.decoy else ''}"
            "<button onclick=\"document.getElementById('integrate').hidden=false\">Integrate calendar</button>"
            f"<h2>Calendar settings</h2><input value=\"{name}\"><div class=gap></div>"
            f"<div id=integrate {'' if self.open else 'hidden'}><h2>Calendar ID</h2>"
            "<p><label>Public address in iCal format "
            f"<input readonly value=\"{google_link(name, 'public')}\"></label></p>"
            f"{row}</div>"), late)

    # -- the same pages for the fake debugging port --

    def fake_page(self, chrome, path: str) -> fake_cdp.FakePage:
        if self.signin and path == "/calendar/r/settings":
            self.signin = False
            page = fake_cdp.FakePage("https://accounts.google.com/signin", "Sign in", "Sign in\nto continue")
            page.elements = [E("Next", (500, 400, 90, 34), on_press=lambda tab: chrome.go(
                tab, self.fake_page(chrome, "/calendar/r/settings")))]
            return page
        name = next((n for n in self.calendars if path == self.path(n)), None)
        page = fake_cdp.FakePage(self.base + path, name or "Settings",
                                 "Settings\nGeneral\nSettings for my calendars\n" + "\n".join(self.calendars))
        if path == "/calendar/u/0/r/week":
            page.text = "October"
            return page
        page.elements = [E("Settings for my calendars", (20, 100, 240, 30))]
        page.elements += [E(n, (30, 140 + 40 * i, 100, 30), on_press=lambda tab, n=n: chrome.go(
            tab, self.fake_page(chrome, self.path(n)))) for i, n in enumerate(self.calendars)]
        if name is None:
            return page
        page.text += f"\nIntegrate calendar\nCalendar settings\n{name}"

        def integrate(tab=None):
            page.text += "\nCalendar ID\nPublic address in iCal format"
            page.inputs.append(google_link(name, "public"))
            if name in self.hidden:
                return
            if self.late and tab is not None:
                chrome._loop.call_later(0.7, secret)
            else:
                secret()

        def secret():
            page.text += "\nSecret address in iCal format"
            page.inputs.append(DOTS if self.cover == "dots" else google_link(name))
            page.elements.append(E("Secret address in iCal format", (300, 600, 620, 34)))
            if self.cover:
                page.elements.append(E(self.eye, (940, 600, 40, 34), on_press=show))

        def show(tab):
            page.inputs[-1] = google_link(name)

        page.elements.append(E("Integrate calendar", (30, 260, 160, 30), on_press=integrate))
        if self.decoy:
            page.elements.insert(0, E(self.eye, (700, 20, 90, 30)))
        if self.open:
            integrate()
        return page


class OutlookSite(_Site):
    base, home = "https://outlook.office.com", "/calendar/options/calendar/SharedCalendars"
    calendars = ("Calendar", "Football")
    levels = ("Can view when I'm busy", "Can view all details")

    def __init__(self, published: tuple = (), hidden: bool = False, bare: bool = False):
        self.published, self.hidden, self.bare = list(published), hidden or bare, bare

    def link(self, name: str = "Calendar") -> str:
        return outlook_link(name)

    def render(self, path: str, query: str) -> tuple[int, str]:
        if not path.endswith("/options/calendar/SharedCalendars"):
            return 200, _page("Mail", "<h1>Inbox</h1>")
        share = ("" if self.bare else "<h2>Share a calendar</h2><p>You can share a calendar with other people.</p>"
                                      "<button>Share</button>")
        rows = "".join(self._row(n) for n in self.published)
        names = "".join(f"<button onclick=\"pick('{n}')\">{n}</button>" for n in self.calendars)
        levels = "".join(f"<button onclick=\"level()\">{html.escape(n)}</button>" for n in self.levels)
        publish = "" if self.hidden else (
            "<h2>Publish a calendar</h2><p>You can publish a calendar and share a link with others.</p>"
            "<button onclick=\"show('names')\">Select a calendar</button>"
            f"<span id=names hidden>{names}</span><br>"
            f"<button onclick=\"show('levels')\">Select permissions</button><span id=levels hidden>{levels}</span><br>"
            f"<button id=publish disabled onclick=\"made()\">Publish</button><div id=rows>{rows}</div>")
        script = ("var name='', may=false; function show(id){document.getElementById(id).hidden=false}"
                  "function ready(){document.getElementById('publish').disabled=!(name && may)}"
                  "function pick(n){name=n;document.getElementById('names').hidden=true;ready()}"
                  "function level(){may=true;document.getElementById('levels').hidden=true;ready()}"
                  "var made_rows=" + json.dumps({n: self._row(n) for n in self.calendars}) + ";"
                  "function made(){document.getElementById('rows').innerHTML+=made_rows[name]}")
        return 200, _page("Shared calendars", f"<nav><button>Shared calendars</button></nav>{share}{publish}",
                          "" if self.hidden else script)

    @staticmethod
    def _row(name: str) -> str:
        page, file = outlook_link(name, "html"), outlook_link(name)
        return (f"<div>{name} HTML: <a href=\"{page}\">{page}</a><br>ICS: <a href=\"{file}\">{file}</a><br>"
                "<button>Unpublish</button><button>Reset links</button></div>")

    def fake_page(self, chrome, path: str) -> fake_cdp.FakePage:
        if not path.endswith("/options/calendar/SharedCalendars"):
            return fake_cdp.FakePage(self.base + path, "Mail", "Inbox")
        page = fake_cdp.FakePage(self.base + path, "Shared calendars", "Shared calendars")
        if not self.bare:
            page.text += "\nShare a calendar\nYou can share a calendar with other people.\nShare"
            page.elements.append(E("Share", (300, 120, 90, 34)))
        if self.hidden:
            return page
        page.text += "\nPublish a calendar\nYou can publish a calendar and share a link with others.\nPublish"
        chosen = {}

        def row(name):
            page.text += f"\n{name} HTML: {outlook_link(name, 'html')}\nICS: {outlook_link(name)}\nUnpublish"
            page.elements.append(E("Unpublish", (300, 500 + 40 * len(page.elements), 120, 34)))

        def publish(tab):
            if len(chosen) == 2:
                row(chosen["name"])

        page.elements += [E("Select a calendar", (300, 240, 200, 34), on_press=lambda tab: None),
                          E("Select permissions", (300, 300, 200, 34), on_press=lambda tab: None),
                          E("Publish", (300, 360, 110, 34), on_press=publish)]
        page.elements += [E(n, (520, 240 + 30 * i, 120, 28), on_press=lambda tab, n=n: chosen.update(name=n))
                          for i, n in enumerate(self.calendars)]
        page.elements += [E(n, (520, 320 + 30 * i, 220, 28), on_press=lambda tab, n=n: chosen.update(level=n))
                          for i, n in enumerate(self.levels)]
        for name in self.published:
            row(name)
        return page


class LocalStage(ChromiumStage):
    """The stage of a real browser, on a site that is not Slack's: `goto` takes a path."""

    def goto(self, path: str) -> None:
        self.cdp().evaluate(f"location.href = {path!r}")
        until(lambda: self.url().endswith(path), 10, f"{path} to open")


class CalendarConnect:
    """The connection service's client, as a module. Two of them share `store`: one is the browser service's, one the
    recipe's own. `after` is what the connection goes through once something is stored, a state and a note for each time
    it is asked for, the last one for good."""

    ConnectError = connect_client.ConnectError
    ConnectUnavailable = connect_client.ConnectUnavailable

    def __init__(self, store: dict, after=(("ok", ""),), before=("setup", ""), name: str = "Work", held: tuple = (),
                 broken: bool = False):
        self.store, self.after, self.before, self.name, self.held = store, list(after), before, name, held
        self.broken = broken             # what another connection holds does not work there
        self.calls: list[tuple[str, dict]] = []
        self.fail: BaseException | None = None
        self.wait = None                 # a threading.Event the service waits for before it answers
        self.id = "calendar:c1"

    def request(self, op, timeout=2.0, **args):
        self.calls.append((op, dict(args)))
        if self.wait is not None:
            self.wait.wait(timeout)
        if self.fail is not None:
            raise self.fail
        if op == "store_secret":
            if args["value"] in self.held:
                raise self.ConnectError("That calendar is here already. I'll look at it again." if self.broken
                                        else "That calendar is already connected.", "refused")
            self.store[args["name"]] = args["value"]
            return {"stored": True}
        if op == "connections":
            state, note = self.before
            if self.store:
                state, note = self.after.pop(0) if len(self.after) > 1 else self.after[0]
            return {"connections": [{"id": "slack:w1", "kind": "slack", "state": "ok"},
                                    {"id": self.id, "kind": "calendar", "service": "calendar", "name": self.name,
                                     "state": state, "note": note}]}
        raise self.ConnectError("That is not something the fake knows.", "bad_request")
