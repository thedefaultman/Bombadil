"""Connecting a calendar (src/bombadil/connect/calendar_setup.py): the walks through Google's and Outlook's settings,
run the way test_slack_setup.py runs Slack's (blocking in a thread, against the real browser service on a real socket,
with a "person" who presses what is pointed at), and the private link as text: copied, typed, on the clipboard.

Each walk is run on both backends where a Chromium can be started here: a real headless Chromium showing the imitations
of tests/browserd_fakes/calendar_pages.py, and the fake debugging port with models of the same pages, which are at the
services' own addresses there. Nothing here has met Google's or Microsoft's real pages.
"""

import inspect
import json
import logging
import os
import re
import stat
import threading
import time
from urllib.parse import quote

import pytest
from browserd_fakes import chromium
from browserd_fakes.calendar_pages import (
    CalendarConnect,
    GoogleSite,
    LocalStage,
    OutlookSite,
    google_link,
    outlook_link,
)
from browserd_fakes.runner import ServiceThread
from browserd_fakes.stage import FakeStage, until
from test_slack_setup import NoCalls, Odd, Recorder

from bombadil.browserd import service
from bombadil.connect import calendar_setup, protocol
from bombadil.connect import client as connect_client
from bombadil.connect import service as connect_service
from bombadil.connect import watch as connect_watch

CID = "calendar:c1"
CONNECTED = {"ok": True, "say": "Your calendar “Work” is connected."}
INTEGRATE, EYE, PUBLISH = "Yours: Integrate calendar", "Yours: Show", "Yours: Publish"
STOPPED = {"ok": False, "say": calendar_setup.SAY_STOPPED}
THE_OPS = {"open", "tabs", "point", "find", "read", "take", "unpoint"}
HEX = "0a1b2c3d" * 4
GOOGLE = f"https://calendar.google.com/calendar/ical/alex%40example.com/private-{HEX}/basic.ics"
TIMES = {name: getattr(calendar_setup, name) for name in ("LINK_WAIT_S", "UNSHOWN_AFTER_S", "UNCHOSEN_AFTER_S")}


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    """The recipe looks at its page more often here, and believes it sooner."""
    for name, value in (("PAUSE_S", 0.1), ("SHOW_AFTER_S", 0.3), ("HIDDEN_AFTER_S", 1.2), ("BARE_AFTER_S", 1.6),
                        ("UNSHOWN_AFTER_S", 1.2), ("UNCHOSEN_AFTER_S", 2.4)):
        monkeypatch.setattr(calendar_setup, name, value)


@pytest.fixture(scope="module")
def chrome_proc():
    proc = chromium.Chromium()
    try:
        proc.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    yield proc
    proc.stop()


@pytest.fixture(params=["fake", "chromium"])
def make_stage(request, home, monkeypatch):
    """`make_stage(site)`: a place to run a recipe in, on this backend. On Chromium the pages are local, so the
    recipe is told that the service's addresses are there."""
    made = []

    def make(site):
        if request.param == "fake":
            stage = FakeStage(site)
        else:
            stage = LocalStage(request.getfixturevalue("chrome_proc"), site)
            google, outlook = calendar_setup.PROVIDERS["google"], calendar_setup.PROVIDERS["outlook"]
            here = "^" + re.escape(stage.pages.base + "/")
            monkeypatch.setattr(google, "pages", stage.pages.base + "/calendar/")
            monkeypatch.setattr(outlook, "pages", {"outlook.office.com": stage.pages.base + "/calendar/"})
            for provider in (google, outlook):
                monkeypatch.setattr(provider, "site", here)
        made.append(stage)
        return stage
    yield make
    for stage in made:
        stage.close()


@pytest.fixture
def fake_stage(home):
    """The stand-in browser alone: what is about addresses, and what only a stand-in can be made to do."""
    made = []

    def make(site):
        made.append(FakeStage(site))
        return made[-1]
    yield make
    for stage in made:
        stage.close()


class Run:
    """One `run_setup` in a thread, with the browser service its calls go to."""

    def __init__(self, stage, opener=None, **connection):
        self.stage, self.store = stage, {}
        self.taker = CalendarConnect(self.store, **connection)       # the browser service's: where `take` stores
        self.asked = CalendarConnect(self.store, **connection)       # the recipe's own
        self.runner = ServiceThread(service.Service(devtools=stage.devtools, connect=self.taker, opener=opener)).start()
        self.browserd, self.said, self.result = Recorder(), [], None
        self.cancel = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True, name="calendar-setup-under-test")

    def _run(self):
        provider = "google" if isinstance(self.stage.site, GoogleSite) else "outlook"
        self.result = calendar_setup.run_setup(CID, provider, self.said.append, self.cancel.is_set,
                                               browserd=self.browserd, connect=self.asked)

    def start(self) -> "Run":
        self.thread.start()
        return self

    def done(self, timeout: float = 30.0) -> dict:
        self.thread.join(timeout)
        assert not self.thread.is_alive(), f"the recipe did not finish in {timeout} s; it said {self.said}"
        return self.result

    def stored(self) -> list[tuple]:
        """What was stored, by whom."""
        return [(who, args["name"]) for who, connect in (("browserd", self.taker), ("recipe", self.asked))
                for op, args in connect.calls if op == "store_secret"]

    def close(self) -> None:
        self.cancel.set()
        self.thread.join(10)
        self.runner.stop()


@pytest.fixture
def runs():
    made = []

    def make(stage, **kw) -> Run:
        made.append(Run(stage, **kw))
        return made[-1]
    yield make
    for run in made:
        run.close()


def publish(stage, name="Calendar", level="Can view all details"):
    """What the person does on Outlook's page: choose, choose, press what is pointed at."""
    stage.press("Select a calendar")
    stage.press(name)
    stage.press("Select permissions")
    stage.press(level)
    assert stage.press_pointed(PUBLISH) == "Publish"


# -- Google --

@pytest.mark.parametrize("late", [False, True], ids=["at once", "drawn a moment after the public one"])
def test_google_the_secret_address_goes_from_the_page_into_the_connection(make_stage, runs, late):
    site = GoogleSite(late=late)
    stage = make_stage(site)
    run = runs(stage).start()
    stage.press("Work")
    assert stage.press_pointed(INTEGRATE) == "Integrate calendar"
    assert run.done() == CONNECTED
    assert run.store == {"link": site.link("Work")} and run.stored() == [("browserd", "link")]
    assert run.said == [calendar_setup.SAY_GOOGLE, calendar_setup.SAY_INTEGRATE, calendar_setup.SAY_TAKEN]
    assert stage.pointer_label() is None and set(run.browserd.ops()) <= THE_OPS


def test_google_a_page_that_shows_everything_needs_no_press_but_the_choice(make_stage, runs):
    site = GoogleSite(open=True)
    stage = make_stage(site)
    run = runs(stage, name="Football").start()
    until(lambda: stage.pointer_label() == "Yours: choose the calendar", 15, "the calendars to be pointed at")
    stage.press("Football")
    assert run.done() == {"ok": True, "say": "Your calendar “Football” is connected."}
    assert run.store == {"link": site.link("Football")}


def test_google_an_address_in_a_field_that_shows_dots_is_taken_as_it_is(make_stage, runs):
    site = GoogleSite(cover="password")
    stage = make_stage(site)
    run = runs(stage).start()
    stage.press("Work")
    stage.press_pointed(INTEGRATE)
    assert run.done() == CONNECTED
    assert run.store == {"link": site.link("Work")} and calendar_setup.SAY_SHOW not in run.said


@pytest.mark.parametrize("eye", ["Show secret address", "Show"])
def test_google_an_address_that_is_only_dots_is_shown_by_the_eye_first(make_stage, runs, eye):
    site = GoogleSite(cover="dots", eye=eye)
    stage = make_stage(site)
    run = runs(stage).start()
    stage.press("Work")
    stage.press_pointed(INTEGRATE)
    stage.press_pointed(EYE)
    assert run.done() == CONNECTED
    assert run.said == [calendar_setup.SAY_GOOGLE, calendar_setup.SAY_INTEGRATE, calendar_setup.SAY_SHOW,
                        calendar_setup.SAY_TAKEN]
    assert run.store == {"link": site.link("Work")}


def test_google_a_button_with_the_same_word_elsewhere_is_not_pointed_at(make_stage, runs):
    stage = make_stage(GoogleSite(cover="dots", eye="Show", decoy=True, open=True))
    run = runs(stage).start()
    stage.press("Work")
    until(lambda: calendar_setup.SAY_SHOW in run.said, 15, "the eye to be asked for")
    seen = len(run.browserd.calls)
    until(lambda: len(run.browserd.calls) > seen + 12, 10, "a few more looks")
    assert EYE not in run.browserd.pointed() and stage.pointer_label() is None


def test_google_with_no_secret_address_the_calendars_own_page_is_kept(make_stage, runs):
    stage = make_stage(GoogleSite(hidden=True))
    run = runs(stage).start()
    stage.press("Work")
    stage.press_pointed(INTEGRATE)
    assert run.done() == {"ok": True, "say": calendar_setup.SAY_GOOGLE_HIDDEN}
    assert run.said == [calendar_setup.SAY_GOOGLE, calendar_setup.SAY_INTEGRATE, calendar_setup.SAY_GOOGLE_UNSHOWN]
    assert run.stored() == [("recipe", "page")]
    assert run.store["page"].endswith("/calendar/r/day")
    if stage.kind == "fake":
        assert run.store == {"page": "https://calendar.google.com/calendar/r/day"}
    assert stage.pointer_label() is None


def test_google_a_calendar_with_no_secret_address_leaves_time_to_choose_another(make_stage, runs, monkeypatch):
    """A holiday calendar or a colleague's shows a public address and no secret one, like one that hides its link."""
    monkeypatch.setattr(calendar_setup, "UNCHOSEN_AFTER_S", 30.0)
    site = GoogleSite(hidden=("Football",))
    stage = make_stage(site)
    run = runs(stage).start()
    stage.press("Football")
    stage.press_pointed(INTEGRATE)
    until(lambda: calendar_setup.SAY_GOOGLE_UNSHOWN in run.said, 15, "the missing link to be said")
    time.sleep(1.5)
    assert run.said.count(calendar_setup.SAY_GOOGLE_UNSHOWN) == 1 and run.thread.is_alive() and run.store == {}
    stage.press("Work")
    stage.press_pointed(INTEGRATE)
    assert run.done() == CONNECTED
    assert run.store == {"link": site.link("Work")} and run.stored() == [("browserd", "link")]


def test_google_the_next_calendar_that_shows_no_link_has_the_whole_time_too(fake_stage, runs):
    stage = fake_stage(GoogleSite(hidden=True, open=True))
    run = runs(stage).start()
    stage.press("Football")
    until(lambda: calendar_setup.SAY_GOOGLE_UNSHOWN in run.said, 15, "the missing link to be said")
    chosen = time.monotonic()
    stage.press("Work")
    assert run.done()["say"] == calendar_setup.SAY_GOOGLE_HIDDEN
    assert time.monotonic() - chosen >= calendar_setup.UNCHOSEN_AFTER_S
    assert run.said.count(calendar_setup.SAY_GOOGLE_UNSHOWN) == 2


def test_the_time_to_choose_another_calendar_is_enough_to_read_and_press():
    assert TIMES["UNSHOWN_AFTER_S"] <= 3 and TIMES["UNCHOSEN_AFTER_S"] >= 15
    assert TIMES["UNCHOSEN_AFTER_S"] < TIMES["LINK_WAIT_S"]


@pytest.mark.parametrize("provider, page", [("google", "https://calendar.google.com/calendar/r/day"),
                                            ("outlook", "https://outlook.office.com/calendar/view/day")])
def test_a_second_calendar_that_hides_its_link_adds_nothing_and_says_so(fake_stage, runs, provider, page):
    """The page that is kept is one address for the whole service, and another connection has it already."""
    stage = fake_stage(GoogleSite(hidden=True, open=True) if provider == "google" else OutlookSite(hidden=True))
    run = runs(stage, held=(page,)).start()
    if provider == "google":
        stage.press("Football")
    name = "Google Calendar" if provider == "google" else "Outlook"
    assert run.done() == {"ok": True, "drop": True, "say": f"This calendar hides its private link. {name}'s own page "
                                                           "is connected already, so there is nothing to add."}
    assert run.store == {}


def test_a_page_that_is_refused_for_another_reason_is_a_failure(fake_stage, runs):
    stage = fake_stage(OutlookSite(hidden=True))
    run = runs(stage).start()
    until(lambda: calendar_setup.SAY_OUTLOOK in run.said, 15, "the page to open")
    run.asked.fail = connect_client.ConnectError("That is not a calendar's link. Copy it again.", "bad_request")
    assert run.done() == {"ok": False, "say": "That is not a calendar's link. Copy it again."}


def test_google_a_calendar_that_is_connected_already_leaves_the_choice_open(make_stage, runs):
    site = GoogleSite(open=True)
    stage = make_stage(site)
    run = runs(stage, held=(site.link("Work"),), name="Football").start()
    stage.press("Work")
    until(lambda: calendar_setup.SAY_GOOGLE_ALREADY in run.said, 15, "the refusal to be said")
    assert run.store == {} and run.thread.is_alive()
    stage.press("Football")
    assert run.done()["ok"] is True and run.store == {"link": site.link("Football")}
    assert run.said == [calendar_setup.SAY_GOOGLE, calendar_setup.SAY_GOOGLE_ALREADY, calendar_setup.SAY_TAKEN]


def test_google_what_is_said_first_is_true_of_a_sign_in_too(make_stage, runs, monkeypatch):
    monkeypatch.setattr(calendar_setup, "HINT_AFTER_S", 0.2)
    if (stage := make_stage(GoogleSite(signin=True, open=True))).kind == "chromium":
        # the imitation's sign-in is on the same host as the rest: only its settings are Google's then
        monkeypatch.setattr(calendar_setup.PROVIDERS["google"], "site",
                            "^" + re.escape(stage.pages.base) + "/(?=calendar)")
    run = runs(stage).start()
    until(lambda: sum(1 for c in run.browserd.calls if "Sign in" in str(c.get("result"))) > 4, 15,
          "the sign-in to be seen")
    assert run.said == [calendar_setup.SAY_GOOGLE] and stage.pointer_label() is None
    assert "Sign in if Google asks." in run.said[0] and "are open." not in run.said[0]
    stage.press("Next")
    stage.press("Work")
    assert run.done() == CONNECTED


def test_google_is_asked_for_its_settings_and_a_link_is_taken_nowhere_else(fake_stage, runs, monkeypatch):
    monkeypatch.setattr(calendar_setup, "HINT_AFTER_S", 0.2)
    site = GoogleSite()
    stage = fake_stage(site)
    run = runs(stage).start()
    until(lambda: stage.pointer_label(), 15, "the settings to open")
    assert stage.opened() == ["https://calendar.google.com/calendar/r/settings"]
    stage.goto("/calendar/u/0/r/week")
    tab = next(iter(stage.chrome.tabs))
    stage.chrome.page(tab).text = f"An event of somebody else's: {site.link('Work')}"
    until(lambda: any(s.startswith("Open Settings, behind the gear") for s in run.said), 15, "the way back to be said")
    assert run.store == {} and run.thread.is_alive()
    pages = calendar_setup.PROVIDERS["google"]
    for path, here in (("r/settings", True), ("u/2/r/settings/calendar/d29yaw", True), ("r/week", False)):
        assert bool(re.search(pages.site + pages.settings, pages.pages + path)) is here, path
    assert not re.search(pages.site, "https://calendar.google.com.example.com/calendar/r/settings")


# -- Outlook --

def test_outlook_the_person_publishes_and_the_ics_address_is_taken(make_stage, runs):
    stage = make_stage(OutlookSite())
    run = runs(stage, name="Calendar").start()
    until(lambda: stage.pointer_label() == PUBLISH, 15, "Publish to be pointed at")
    assert run.said == [calendar_setup.SAY_OUTLOOK] and "which changes it" in run.said[0]    # before any press
    assert run.store == {}
    publish(stage)
    assert run.done() == {"ok": True, "say": "Your calendar “Calendar” is connected."}
    assert run.store == {"link": outlook_link("Calendar")} and run.stored() == [("browserd", "link")]
    assert stage.pointer_label() is None


def test_outlook_a_calendar_that_is_connected_already_is_passed_over_for_the_next(make_stage, runs):
    """Outlook lists every calendar that was published, so the first link on the page may be another connection's."""
    stage = make_stage(OutlookSite(published=("Calendar",)))
    run = runs(stage, held=(outlook_link("Calendar"),), name="Football").start()
    until(lambda: calendar_setup.SAY_OUTLOOK_ALREADY in run.said, 15, "the refusal to be said")
    assert run.store == {}
    publish(stage, "Football")
    assert run.done()["ok"] is True and run.store == {"link": outlook_link("Football")}


def test_a_calendar_that_is_here_and_does_not_work_ends_the_walk_where_one_was_chosen(fake_stage, runs):
    site = GoogleSite(open=True)
    stage = fake_stage(site)
    run = runs(stage, held=(site.link("Work"),), broken=True).start()
    stage.press("Work")
    assert run.done() == {"ok": True, "drop": True, "say": calendar_setup.AGAIN} and run.store == {}


def test_outlook_one_on_the_page_that_does_not_work_is_passed_over_for_the_next(fake_stage, runs):
    stage = fake_stage(OutlookSite(published=("Calendar",)))
    run = runs(stage, held=(outlook_link("Calendar"),), broken=True, name="Football").start()
    until(lambda: calendar_setup.SAY_OUTLOOK_ALREADY in run.said, 15, "the refusal to be said")
    publish(stage, "Football")
    assert run.done()["ok"] is True and run.store == {"link": outlook_link("Football")}


def test_the_walk_gives_up_with_its_own_words_before_agentd_ends_it():
    longest = calendar_setup.OPEN_S + calendar_setup.LINK_WAIT_S + calendar_setup.CONNECTION_WAIT_S
    assert longest < connect_watch.SETUP_SECONDS


def test_the_sentences_for_a_link_that_is_here_already_are_the_services():
    said = inspect.getsource(connect_service.Service._op_store_secret)
    assert calendar_setup.ALREADY in said and calendar_setup.AGAIN in said


def test_outlook_one_that_is_published_already_is_taken_as_it_is(make_stage, runs):
    stage = make_stage(OutlookSite(published=("Football",)))
    run = runs(stage, after=[("ok", "This link gives busy times only, so events have no names.")], name="Football")
    assert run.start().done() == {"ok": True, "say": "Your calendar “Football” is connected. This link gives busy times "
                                                     "only, so events have no names."}
    assert run.store == {"link": outlook_link("Football")}


@pytest.mark.parametrize("bare", [False, True], ids=["sharing and no publishing", "neither"])
def test_outlook_without_publish_its_own_page_is_kept(make_stage, runs, bare):
    stage = make_stage(OutlookSite(hidden=True, bare=bare))
    run = runs(stage).start()
    assert run.done() == {"ok": True, "say": calendar_setup.SAY_OUTLOOK_HIDDEN}
    assert run.stored() == [("recipe", "page")] and run.store["page"].endswith("/calendar/view/day")
    if stage.kind == "fake":
        assert run.store == {"page": "https://outlook.office.com/calendar/view/day"}


def test_outlook_unpublish_is_never_pointed_at_for_publish(fake_stage, runs):
    site = OutlookSite(published=("Calendar",))
    stage = fake_stage(site)
    run = runs(stage, held=(outlook_link("Calendar"),)).start()
    until(lambda: stage.pointer_label() == PUBLISH, 15, "Publish to be pointed at")
    page = stage.chrome.page(next(iter(stage.chrome.tabs)))
    page.elements = [e for e in page.elements if e.label != "Publish"]      # drawn again without the button
    page.clear()
    seen = len(run.browserd.calls)
    until(lambda: len(run.browserd.calls) > seen + 15, 10, "a few more looks")
    assert stage.pointer_label() is None and run.browserd.pointed() == [PUBLISH]


@pytest.mark.parametrize("tabs, expected", [
    ([], "https://outlook.office.com/calendar/"),
    (["https://example.com/", "https://outlook.live.com/mail/0/"], "https://outlook.live.com/calendar/0/"),
    (["https://outlook.office365.com/mail/"], "https://outlook.office365.com/calendar/"),
    (["https://outlook.live.com.example.com/"], "https://outlook.office.com/calendar/"),
])
def test_outlook_opens_on_the_account_that_is_open_already(fake_stage, runs, tabs, expected):
    stage = fake_stage(OutlookSite())
    for url in tabs:
        stage.chrome.add_tab(stage.site.fake_page(stage.chrome, "/mail"))
        stage.chrome.page(next(iter(stage.chrome.tabs))).url = url
    run = runs(stage).start()
    until(stage.opened, 15, "the page to open")
    assert stage.opened() == [expected + "options/calendar/SharedCalendars"]
    run.cancel.set()
    assert run.done() == STOPPED
    outlook = calendar_setup.PROVIDERS["outlook"]
    assert re.search(outlook.site + outlook.settings, stage.opened()[0])


# -- the link stays out of everything --

@pytest.mark.parametrize("site", [GoogleSite(cover="dots", open=True), OutlookSite()], ids=["google", "outlook"])
def test_the_link_goes_through_take_and_is_in_nothing_else(make_stage, runs, capsys, caplog, site):
    caplog.set_level(logging.DEBUG)
    google = isinstance(site, GoogleSite)
    stage = make_stage(GoogleSite(cover="dots", open=True) if google else OutlookSite())
    run = runs(stage).start()
    if google:
        stage.press("Work")
        stage.press_pointed(EYE)
    else:
        publish(stage)
    assert run.done()["ok"] is True
    link = run.store["link"]
    assert calendar_setup.is_private_link(link) and calendar_setup.clean_link(link) == link
    out, err = capsys.readouterr()
    everything = json.dumps([run.browserd.calls, run.said, run.result, run.asked.calls], default=str) + out + err \
        + caplog.text
    keys = re.findall(r"[0-9a-f]{32,}", link)
    assert keys and link not in everything and not any(key in everything for key in keys)
    assert "store_secret" not in [op for op, _args in run.asked.calls]


@pytest.mark.parametrize("fail, said", [
    (connect_client.ConnectError("That is not a calendar's link. Copy it again.", "bad_request"),
     "That is not a calendar's link. Copy it again. Setup stopped."),
    (RuntimeError(f"it broke on {google_link('Work')}"), "Connections could not take it just now. Setup stopped."),
])
def test_a_link_that_is_not_taken_ends_it_in_a_sentence_without_the_link(fake_stage, runs, capsys, fail, said):
    stage = fake_stage(GoogleSite(open=True))
    run = runs(stage)
    run.taker.fail = fail
    run.start()
    stage.press("Work")
    assert run.done() == {"ok": False, "say": said}
    out, err = capsys.readouterr()
    assert "private-" not in out + err + repr(run.said) + repr(run.result)


@pytest.mark.parametrize("provider, link", [("google", google_link("Work")), ("outlook", outlook_link("Calendar")),
                                            ("outlook", "https://outlook.live.com/owa/calendar/" + "0a1b2c3d-" * 4
                                             + "0a1b/feedf00d-0a1b/cid-FEEDF00D0A1B/calendar.ics")])
def test_the_pattern_takes_the_address_whole_and_is_quick_about_anything(provider, link):
    shape = calendar_setup.PROVIDERS[provider].link
    assert len(shape) <= service.MAX_PATTERN
    pattern = re.compile(shape)
    for text in (link, f"ICS: {link}\nReset", f"<{link}>", f"({link})", f"{link}?x=1"):
        assert pattern.search(text).group(0) == link, text
    for text in (link.replace("https", "http"), link.replace(".ics", ".html"), link + "x",
                 link.replace(".com", ".com.example.com", 1),
                 link.replace("private-", "public-") if provider == "google" else link.replace("/owa", "")):
        assert pattern.search(text) is None, text
    start = link[:link.index("/", 45)]
    for text in (start * 4000, (start + "/") * 4000, start + "a" * 200_000, start + "/a" * 90_000, "https://" * 25_000):
        began = time.monotonic()
        assert pattern.search(text) is None
        assert time.monotonic() - began < 1.0, text[:60]


# -- how it ends --

@pytest.mark.parametrize("after, expected", [
    ([("setup", ""), ("setup", ""), ("ok", "")], CONNECTED),
    ([("error", "That link does not lead to a calendar.")],
     {"ok": False, "say": "The calendar could not be read: “That link does not lead to a calendar.”"}),
    ([("setup", "I could not read that calendar yet. I'll keep trying.")],
     {"ok": False, "waits": True, "say": "The private link is stored. I could not read that calendar yet. I'll keep trying."}),
    ([("setup", "")], {"ok": False, "waits": True, "say": calendar_setup.SAY_UNREAD}),
], ids=["ok after a moment", "not a calendar", "not reached", "no word"])
def test_what_became_of_the_calendar_is_what_it_ends_with(fake_stage, runs, monkeypatch, after, expected):
    monkeypatch.setattr(calendar_setup, "CONNECTION_WAIT_S", 0.6)
    stage = fake_stage(GoogleSite(open=True))
    run = runs(stage, after=after).start()
    stage.press("Work")
    assert run.done() == expected


@pytest.mark.parametrize("comes_back", [True, False])
def test_a_service_that_is_away_once_it_has_the_link_is_no_failure(fake_stage, runs, monkeypatch, comes_back):
    """It is started anew just then: what is stored is stored, and the calendar is read when it is back."""
    monkeypatch.setattr(calendar_setup, "CONNECTION_WAIT_S", 20.0 if comes_back else 0.6)
    stage = fake_stage(GoogleSite(open=True))
    run = runs(stage)
    take = run.taker.request

    def last(op, timeout=2.0, **args):
        got = take(op, timeout, **args)
        run.asked.fail = connect_client.ConnectUnavailable("closed")
        return got
    run.taker.request = last
    run.start()
    stage.press("Work")
    until(lambda: run.said[-1:] == [calendar_setup.SAY_TAKEN], 15, "the link to be taken")     # nothing left to press
    if comes_back:
        time.sleep(0.5)
        assert run.thread.is_alive()
        run.asked.fail = None
    assert run.done() == (CONNECTED if comes_back else
                          {"ok": False, "waits": True, "say": calendar_setup.SAY_UNREAD})


def test_what_was_wrong_before_is_not_said_of_the_new_link(fake_stage, runs, monkeypatch):
    gone = ("error", "The private link of this calendar no longer works. Connect it again.")
    stage = fake_stage(GoogleSite(open=True))
    run = runs(stage, before=gone, after=[gone, gone, ("ok", "")]).start()
    stage.press("Work")
    assert run.done() == CONNECTED
    monkeypatch.setattr(calendar_setup, "CONNECTION_WAIT_S", 0.4)
    other = fake_stage(GoogleSite(open=True))
    run.close()
    again = runs(other, before=gone, after=[gone]).start()
    other.press("Work")
    assert again.done() == {"ok": False, "say": f"The calendar could not be read: “{gone[1]}”"}    # it still is


def test_a_link_that_never_comes_ends_it_after_its_time(fake_stage, runs, monkeypatch):
    monkeypatch.setattr(calendar_setup, "LINK_WAIT_S", 0.8)
    monkeypatch.setattr(calendar_setup, "HINT_AFTER_S", 0.2)
    stage = fake_stage(GoogleSite())
    stage.chrome.page_factory = lambda url: stage.site.fake_page(stage.chrome, "/calendar/u/0/r/week")
    run = runs(stage).start()
    assert run.done() == {"ok": False, "say": calendar_setup.SAY_GAVE_UP}
    assert run.said == [calendar_setup.SAY_GOOGLE, calendar_setup.PROVIDERS["google"].hint_open]
    assert run.store == {}


def test_a_page_closed_in_the_middle_is_a_sentence(fake_stage, runs):
    stage = fake_stage(OutlookSite())
    run = runs(stage).start()
    until(lambda: stage.pointer_label() == PUBLISH, 15, "Publish to be pointed at")
    stage.close_page()
    assert run.done() == {"ok": False, "say": "That page is gone. Setup stopped."}


@pytest.mark.parametrize("provider", ["google", "outlook"])
def test_a_browser_that_is_not_there_is_a_sentence(fake_stage, runs, provider):
    def opener(url, devtools=None):
        raise RuntimeError("chromium is not installed")
    stage = fake_stage(GoogleSite() if provider == "google" else OutlookSite())
    stage.chrome.stop()                     # Outlook asks for the open pages first, and there is no browser to say
    run = runs(stage, opener=opener).start()
    assert run.done() == {"ok": False, "say": "The browser is not installed on this computer. Setup stopped."}
    assert run.said == []


def test_services_that_are_not_running_are_a_sentence_before_anything_opens(home):
    connect = CalendarConnect({})
    assert calendar_setup.run_setup(CID, "google", [].append, connect=connect) == {
        "ok": False, "say": "The browser service is not running. Setup stopped."}
    connect.fail = connect_client.ConnectUnavailable("no socket")
    assert calendar_setup.run_setup(CID, "google", [].append, browserd=NoCalls(), connect=connect) == {
        "ok": False, "say": "Connections are not running yet."}
    connect.fail, connect.id = None, "calendar:c2"
    assert calendar_setup.run_setup(CID, "outlook", [].append, browserd=NoCalls(), connect=connect) == {
        "ok": False, "say": "That connection is not there any more."}
    assert calendar_setup.run_setup(CID, "google", [].append, browserd=Odd(), connect=CalendarConnect({})) == {
        "ok": False, "say": "The browser service did not answer as expected. Setup stopped."}


@pytest.mark.parametrize("connection", ["slack:w1", "../x", "", None, 5, "calendar:"])
def test_only_a_calendar_connection_is_set_up(home, connection):
    assert calendar_setup.run_setup(connection, "google", [].append, browserd=NoCalls(), connect=NoCalls()) == {
        "ok": False, "say": "That is not a calendar connection."}


@pytest.mark.parametrize("provider", ["yahoo", "", None, ["google"]])
def test_only_the_providers_there_are(home, provider):
    got = calendar_setup.run_setup(CID, provider, [].append, browserd=NoCalls(), connect=NoCalls())
    assert got == {"ok": False, "say": "I can take a calendar's private link from Google and from Outlook."}


# -- calling it off --

def test_cancelling_is_answered_within_a_second_and_takes_the_pointer_away(make_stage, runs):
    stage = make_stage(OutlookSite())
    run = runs(stage).start()
    until(lambda: stage.pointer_label() == PUBLISH, 15, "Publish to be pointed at")
    started = time.monotonic()
    run.cancel.set()
    assert run.done(5) == STOPPED and time.monotonic() - started < 1.0
    assert stage.pointer_label() is None and run.store == {}


@pytest.mark.parametrize("when", ["before anything opened", "the page being kept", "the calendar being read"])
def test_cancelling_does_not_wait_for_a_connection_service_that_does_not_answer(fake_stage, runs, when):
    stage = fake_stage(GoogleSite(open=True, hidden=when == "the page being kept"))
    run = runs(stage, after=[("setup", "")])
    stuck = threading.Event()
    if when == "before anything opened":
        run.asked.wait = stuck
        run.start()
        until(lambda: run.asked.calls, 10, "the first question")
    else:
        run.start()
        until(lambda: calendar_setup.SAY_GOOGLE in run.said, 15, "the settings to open")
        run.asked.wait = stuck
        asked = len(run.asked.calls)
        stage.press("Work")
        until(lambda: len(run.asked.calls) > asked, 15, "the question that is not answered")
    started = time.monotonic()
    run.cancel.set()
    assert run.done(5) == STOPPED and time.monotonic() - started < 1.0
    stuck.set()


def test_cancelled_before_it_starts_it_opens_nothing(home):
    assert calendar_setup.run_setup(CID, "outlook", [].append, lambda: True, browserd=NoCalls(),
                                    connect=CalendarConnect({})) == STOPPED


# -- a private link as text --

SCHOOL = "https://canvas.acme.example/feeds/calendars/user_" + "aB3dE5" * 6 + ".ics"
MOODLE = f"https://moodle.acme.example/calendar/export_execute.php?userid=5&authtoken={HEX}&preset_what=all"
ICLOUD = "p01-caldav.icloud.com/published/2/" + "MTIzNDU2" * 6
UUID = "3f2504e0-4f89-41d3-9a0c-0305e82c3301"
LIVE = (f"https://outlook.live.com/owa/calendar/{'0' * 8}-0000-0000-0000-{'0' * 12}/{UUID}/cid-FEEDF00D0A1B2C3D/"
        "calendar.ics")
PUBLIC = f"https://calendar.google.com/calendar/ical/{HEX}%40group.calendar.google.com/public/basic.ics"


@pytest.mark.parametrize("text, expected", [
    (GOOGLE, GOOGLE), (f"  {GOOGLE}\n", GOOGLE), (f"<{GOOGLE}>", GOOGLE), (SCHOOL, SCHOOL), (MOODLE, MOODLE),
    (outlook_link("Calendar"), outlook_link("Calendar")),
    ("webcal://calendar.example.com/team.ics", "https://calendar.example.com/team.ics"),
    ("WEBCAL://calendar.example.com/team.ics?key=1#top", "https://calendar.example.com/team.ics?key=1"),
    (f"webcal://{ICLOUD}", f"https://{ICLOUD}"),
    ("https://calendar.example.com/calendar/ical/9/x", "https://calendar.example.com/calendar/ical/9/x"),
])
def test_a_calendars_link_is_taken_from_what_was_copied(text, expected):
    assert calendar_setup.clean_link(text) == expected
    assert protocol.web_url(expected) == expected and len(expected) < 2000


@pytest.mark.parametrize("text", [
    "", "   ", None, 5, "today", "https://", "https:///x.ics", "webcal://", "https://example.com",
    GOOGLE.replace("https", "http"), f"my calendar is {GOOGLE}", f"{GOOGLE}\n{GOOGLE}", "calendar.example.com/team.ics",
    "https://calendar.google.com/calendar/embed?src=alex%40example.com", outlook_link("Calendar", "html"),
    "https://example.com/politics", "https://example.com/a.icsx", "https://example.com/get?file=team.ics",
    "https://example.com/published/2026/a-page", "https://alex:pw@example.com/team.ics", "file:///home/alex/team.ics",
    "https://example.com:99999/team.ics", "https://example.com/te\u200bam.ics", "https://[/team.ics",
    "https://example.com/" + "a" * 2000 + ".ics",
])
def test_anything_else_that_was_copied_is_none(text):
    assert calendar_setup.clean_link(text) is None


@pytest.mark.parametrize("text, link", [
    (GOOGLE, GOOGLE), (SCHOOL, SCHOOL), (MOODLE, MOODLE), (outlook_link("Calendar"), outlook_link("Calendar")),
    (f"webcal://{ICLOUD}", f"https://{ICLOUD}"),
    (f"connect calendar {GOOGLE}", GOOGLE), (f"Here is mine: {GOOGLE}, can you add it?", GOOGLE),
    (f"[my calendar]({GOOGLE})", GOOGLE), (GOOGLE.replace("https", "http"), GOOGLE),
    (GOOGLE.removeprefix("https://"), GOOGLE), (f"https://example.com/a-page and\n{SCHOOL}", SCHOOL),
])
def test_the_pill_keeps_a_private_link_wherever_it_stands(text, link):
    assert calendar_setup.is_private_link(text) is True and calendar_setup.private_link(text) == link


@pytest.mark.parametrize("link", [
    LIVE, outlook_link("Calendar"), "https://mail.acme.example/owa/calendar/alex@acme.example/0a1b/calendar.ics",
    "https://cloud.acme.example/remote.php/dav/public-calendars/aB3dE5fG7hJ9kL2m?export",
    "https://cloud.acme.example/remote.php/dav/public-calendars/aBcDeFgHjKmNpQrS?export",      # with no digit in it
    "https://ics.teamup.com/feed/ks4b2c8d9e1f3a5b7c/0.ics", "https://ics.teamup.com/feed/ks44bcdfghjk221133/0.ics",
    f"https://app.example.com/ical/{UUID}/feed.ics", f"https://app.example.com/ical/{UUID.upper()}.ics",
    f"https://app.example.com/feed.ics?id={UUID}", "https://app.example.com/ical/0a1b2c3d4e5f6a7b/feed.ics",
    "https://app.example.com/ical/aaaaaaaaaaaaaaa1/feed.ics", "https://app.example.com/ical/x7KfQ92LmQp4Tz1V.ics",
    "https://app.example.com/ical/x7Kf-92_LmQp4Tz1VbNc3w.ics",                                # a dash is in some keys
    "https://app.example.com/ical/team-calendar-0a1b2c3d4e5f6a7b.ics",
    "https://app.example.com/team.ics?user=5&token=abcdefgh", "https://app.example.com/team.ics?ical_key=abcdefgh",
    f"https://api.example.com/public/v1/{HEX}/team.ics",                 # `public` is Google's word for something else
    f"https://calendar.ics.example.com/feed/{HEX}/0.ics", f"https://app.example.com/ical/Team%20(Nord)/{HEX}.ics",
    f"https://app.example.com/ical/Alex's/{HEX}.ics", f"https://app.example.com/team.ics?of[]=5&token={HEX}",
])
def test_the_shapes_a_private_link_comes_in(link):
    for text in (link, f"connect my calendar {link}", link.replace("https", "webcal"), f"link:{link}, please"):
        assert calendar_setup.private_link(text) == link, text
    assert calendar_setup.clean_link(link) == link             # the service takes it as it is


@pytest.mark.parametrize("name", ["calendar.html", "index.html", "Calendar.HTML", "calendar.html?view=month",
                                  "calendar.html,Work", "calendar.icsReset", ""])
@pytest.mark.parametrize("link", [LIVE, outlook_link("Calendar")], ids=["personal", "work"])
def test_the_page_outlook_publishes_has_the_same_key_and_becomes_its_file(link, name):
    assert calendar_setup.private_link(link.replace("calendar.ics", name)) == link


@pytest.mark.parametrize("link", [GOOGLE, LIVE, MOODLE, f"https://{ICLOUD}"],
                         ids=["google", "outlook", "moodle", "icloud"])
def test_a_private_link_is_found_whatever_is_written_against_it(link):
    bare = link.removeprefix("https://")
    around = ["link:{}", "url={}", "calendar:{}", "my calendar,{}", "URL;VALUE=URI:{}", "seehere{}", "カレンダー{}を追加",
              "({})", "[{}]", "[mine]({}).", "<{}>", "“{}”", "‘{}’", "'{}'", '{{"url":"{}","name":"x"}}', "`{}`",
              "**{}**", "{}.", "{},", "{};", "{}!", "{}?", "{}:", "{}…", "({}),",
              "\u2068{}\u2069", "{}\u200b", "\ufeff{}",
              "https://example.com/a,{}", "https://example.com/a?b=c;{}", f"{PUBLIC},{{}}", f"{PUBLIC}{{}}",
              "https://example.com/?u={}", "https://example.com/x?{}", f"{PUBLIC}?next={{}}",
              "https://web.example.com/2026/{}"]
    for text in around:
        assert calendar_setup.private_link(text.format(link)) == link, text
    for text in ("{}", "link:{}", "url={}", "my calendar,{}", "({})", "//{}", "ttps://{}", "https:/{}", "webcal:{}"):
        assert calendar_setup.private_link(text.format(bare)) == link, text


def test_an_address_in_another_ones_query_is_found_as_it_is_and_escaped():
    for link in (GOOGLE, LIVE):
        once, twice = quote(link, safe=""), quote(quote(link, safe=""), safe="")
        for text in (f"https://www.google.com/url?q={link}&sa=D&ust=1", f"https://www.google.com/url?q={once}&sa=D",
                     f"https://safelinks.example.com/?url={once}&data=05%7C01&reserved=0",
                     f"https://example.com/?u={twice}&x=1", link.replace("/", "\\/")):
            assert calendar_setup.private_link(text) == link, text
    # A link of its own right keeps the address it holds, and what comes after that.
    for link in (f"https://app.example.com/team.ics?from=https://example.com/&token={HEX}",
                 f"https://app.example.com/merge.ics?u={GOOGLE}"):
        assert calendar_setup.private_link(link) == link


def test_the_first_of_several_private_links_is_given_whole():
    school = SCHOOL.replace("aB3", "xY7")
    for between in (",", ";", "|", " ", "\n", "", " and "):
        for first, second in ((GOOGLE, LIVE), (LIVE, GOOGLE), (SCHOOL, school), (f"https://{ICLOUD}", GOOGLE),
                              (MOODLE, GOOGLE)):
            assert calendar_setup.private_link(f"{first}{between}{second}") == first, between


def test_a_name_and_a_password_before_the_host_are_left_out():
    link = "https://cloud.acme.example/remote.php/dav/public-calendars/aB3dE5fG7hJ9kL2m?export"
    assert calendar_setup.private_link(link.replace("https://", "https://alex:made-up@")) == link


def test_a_private_link_with_a_lot_against_it_is_kept_too():
    """It may not lead anywhere any more, which the service then says. It is a key all the same."""
    for after in ("x", "?", "/", ","):
        link = calendar_setup.private_link(GOOGLE + after + "x" * 5000)
        assert link is not None and link.startswith(GOOGLE) and calendar_setup.clean_link(link) == link, after


@pytest.mark.parametrize("text", [
    "", None, "today", "connect calendar", "what is an .ics file", "https://example.com",
    "open https://example.com/ical/",
    "https://calendar.google.com/calendar/u/0/r/settings", "https://calendar.example.com/holidays-2026.ics",
    google_link("Work", "public"), "download https://example.com/My%20calendar%20of%20events%20and%20things%202026.ics",
    "https://calendar.google.com/calendar/ical/" + HEX + "%40group.calendar.google.com/public/basic.ics",
    f"https://example.com/commit/{HEX}", f"https://example.com/share?token={HEX}",
    "the private-beta calendar /ical/ thing",
    "https://meet.google.com/abc-defg-hij", "word " * 5000,
    PUBLIC, f"link:{PUBLIC}", f"https://example.com/?u={quote(PUBLIC, safe='')}", f"{PUBLIC},{PUBLIC}",
    # a long number names a version of a file on GitHub, and an article in a shop
    f"https://github.com/acme/holidays/blob/{HEX}0a1b2c3d/de.ics",
    f"https://raw.githubusercontent.com/acme/holidays/{HEX}0a1b2c3d/de.ics",
    f"https://shop.example.com/products/wall-calendar-2026/B0C1D2E3F4A5B6C7?ref={HEX}",
    # one concert, by its name, its day or its number
    "https://tickets.example.com/events/Summer-Concert-2026-Open-Air.ics",
    "https://tickets.example.com/openairsommerfestival2026.ics", "https://tickets.example.com/SummerConcert2026.ics",
    "https://tickets.example.com/20261224T193000Z.ics",
    "https://tickets.example.com/concert-20261224T193000Z-20261224T220000Z.ics?id=1234567890123456789",
    "https://d111111abcdef8k2m9.example.net/concert.ics", "https://tickets.example.com/concert.ics?key=1",
    # about calendars, and not one
    "https://blog.example.com/ical/why-calendars-matter-3f2a1b4c5d6e", "https://example.com/webcal/ical-format.html",
    "https://support.example.com/calendar/answer/37648?hl=en#zippy=%2Csecret-address-in-ical-format",
    "https://acme.example/exchange/owa/calendar/publish/overview",
    # where a business takes appointments, beside the calendars Outlook publishes
    "https://outlook.office365.com/owa/calendar/Acme@acme.example/bookings/",
    "https://outlook.office365.com/owa/calendar/Acme@acme.example/bookings/s/x7KfQ92LmQp4Tz1VbNc3w2",
    # a file on this machine
    f"/home/alex/acme.example/ical/{HEX}.ics", f"~/.local/share/evolution/calendar/{HEX}/calendar.ics",
    f"file:///home/alex/ical/{HEX}.ics",
])
def test_an_ordinary_address_or_a_sentence_is_not_kept(text):
    assert calendar_setup.is_private_link(text) is False and calendar_setup.private_link(text) is None


@pytest.mark.parametrize("piece", [
    "https://", "https://a.b/ical/", "https://a.b/ical/?u=", "?=a.b/ical/", "a.b/,", "a.b/", "a", "a-", "a_", "a1", "(",
    "%25", "https%3A%2F%2Fa.b%2Fical%2F", ".ics", "/public-calendars/", "/published/2/a", "key=",
    PUBLIC, f"{PUBLIC}?u=",
    f"https://a.b/ical/{'a_' * 900} ", f"https://a.b/ical/{'!' * 1900}a ", "\u200b",
], ids=lambda piece: piece[:24])
def test_looking_for_a_private_link_takes_no_longer_than_the_text_is_long(piece):
    began = time.monotonic()
    assert calendar_setup.private_link(piece * (400_000 // len(piece))) is None
    assert time.monotonic() - began < 1.5


# -- the clipboard --

@pytest.fixture
def pasted(tmp_path, monkeypatch):
    """`pasted(script)`: a wl-paste of the test's own on the path."""
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")

    def make(script: str):
        exe = tmp_path / "bin" / "wl-paste"
        exe.parent.mkdir(exist_ok=True)
        exe.write_text(f"#!/bin/sh\necho \"$@\" > {tmp_path / 'args'}\n{script}\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        return tmp_path / "args"
    return make


def test_what_was_copied_is_read_as_text(pasted):
    args = pasted(f"printf '%s\\n' '{GOOGLE}'")
    assert calendar_setup.clean_link(calendar_setup.read_clipboard()) == GOOGLE
    assert args.read_text().split() == ["--no-newline", "--type", "text"]


def test_only_the_first_lines_of_a_lot_are_read(pasted, monkeypatch):
    pasted("seq 1 100000")
    assert calendar_setup.read_clipboard() == "1\n2\n3\n4\n5"
    pasted("yes aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa | tr -d '\\n'")    # and never ends
    assert len(calendar_setup.read_clipboard()) == calendar_setup.CLIP_BYTES


def test_nothing_to_paste_is_no_words(pasted, tmp_path, monkeypatch):
    pasted("echo 'Nothing is copied' >&2; exit 1")
    assert calendar_setup.read_clipboard() == ""
    monkeypatch.setattr(calendar_setup, "CLIP_SECONDS", 0.2)
    pasted(f"printf '{GOOGLE[:40]}'; exec sleep 20")               # the program it was copied in does not answer
    started = time.monotonic()
    assert calendar_setup.read_clipboard() == "" and time.monotonic() - started < 2.0
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    assert calendar_setup.read_clipboard() == ""


# -- the words --

def test_what_it_says_is_plain_and_fits_a_notice():
    sentences = [getattr(calendar_setup, n) for n in dir(calendar_setup) if n.startswith("SAY_")]
    sentences += [p.hint_open for p in calendar_setup.PROVIDERS.values()]
    assert len(sentences) >= 10
    for sentence in sentences:
        assert sentence.endswith(".") and "!" not in sentence and "  " not in sentence and len(sentence) <= 200, sentence
