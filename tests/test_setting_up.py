"""What `connect_start` and `connect_key` do (connect/setting_up.py, docs/design/setting-up.md): which services may be
started, where each is opened, what the keys are taken from and what is said after. The browser hands, the words on
the screen and the connection service are stand-ins; the same code against a real browser is test_setting_up_e2e.py."""

import asyncio
import re

import pytest

from bombadil.connect import calendar_setup, manifest, setting_up, slack_setup
from bombadil.connect.client import ConnectError
from bombadil.connect.protocol import CALENDAR

APP = "A0ACME1234"


class Hands:
    """The broker's three entry points (browserd/tools.py), with what was asked of them kept."""

    def __init__(self, said=("slack", "linear", "calendar", "outlook")):
        self.said = set(said)
        self.opened: list[tuple[str, str]] = []
        self.taken: list[tuple[str, dict, str]] = []
        self.takes: dict = {"stored": True, "url": f"https://app.slack.com/app-settings/T1/{APP}/general"}
        self.refuses = ""
        self.tabs: list[dict] = []

    def named(self, turn, *words):
        return bool(self.said & set(words))

    async def set_up(self, turn, service, url, typed="", alive=lambda: True, session=None):
        if self.refuses:
            return False, self.refuses
        self.opened.append((service, url))
        return True, "Opened it. Look at it next."

    async def take_key(self, turn, pattern, into, url, typed="", alive=lambda: True, session=None):
        self.taken.append((pattern, into, url))
        return True, "", dict(self.takes)

    async def ask(self, op, timeout, **args):
        assert op == "tabs"
        return {"tabs": self.tabs}


class Says:
    def __init__(self):
        self.quiet: set[str] = set()
        self.handed: list[str] = []
        self.placed: list[str] = []
        self.cids = {"slack": "slack:w1", CALENDAR: "calendar:c1"}
        self.begun = True               # `place` picked up one that was begun before

    def hand_over(self, service):
        self.handed.append(service)
        return self.cids[service]

    async def place(self, service):
        self.placed.append(service)
        self.quiet.add(self.cids[service])
        return self.cids[service], self.begun


class Service:
    """The connection service: `connections` rows and `add_connection`."""

    def __init__(self):
        self.asked: list[tuple[str, dict]] = []
        self.rows: list[dict] = []
        self.added: dict = {}
        self.no = ""                    # what `store_secret` refuses with

    async def __call__(self, op, timeout, **args):
        self.asked.append((op, args))
        if op == "store_secret" and self.no:
            raise ConnectError(self.no, "refused")
        return {"connections": self.rows} if op == "connections" else self.added


class Agenda:
    def __init__(self):
        self.read: list[str] = []

    async def took_place_of(self, cid):
        self.read.append(cid)


@pytest.fixture(autouse=True)
def short(monkeypatch):
    monkeypatch.setattr(setting_up, "POLL_S", 0.01)
    monkeypatch.setattr(setting_up, "CONNECT_WAIT_S", 0.05)
    monkeypatch.setattr(setting_up, "READ_WAIT_S", 0.05)


def made(**more):
    hands, says, service, agenda = Hands(**more), Says(), Service(), Agenda()
    return setting_up.Setups(hands, says, service, agenda), hands, says, service, agenda


def slack_row(*held, state="setup"):
    """The row the Slack driver gives for the tokens held: its steps name what is still to do."""
    steps = [{"id": "create"}] if not held else []
    steps += [{"id": "app_token"}] if "app_token" not in held else []
    steps += [{"id": "install"}, {"id": "user_token"}] if "user_token" not in held else []
    return {"id": "slack:w1", "service": "slack", "state": state, "name": "Acme" if state == "ok" else "",
            "steps": steps if state == "setup" else []}


@pytest.mark.asyncio
@pytest.mark.parametrize("service", setting_up.SERVICES)
async def test_a_service_nobody_asked_for_is_not_started(service):
    setups, hands, says, connect, _ = made(said=())
    ok, text = await setups.start(1, service)
    assert ok is False and "has not asked to connect" in text
    assert hands.opened == [] and says.handed == [] and connect.asked == []


@pytest.mark.asyncio
async def test_a_service_that_is_not_one_is_refused():
    setups, hands, *_ = made()
    ok, text = await setups.start(1, "gmail")
    assert ok is False and "service is one of" in text and hands.opened == []
    assert await setups.key(1, "password") == (False, f"name is one of {', '.join(setting_up.KEYS)}.")


@pytest.mark.asyncio
async def test_a_key_needs_its_setup_started_in_the_same_turn():
    setups, hands, _says, connect, _ = made()
    connect.rows = [slack_row()]
    for name in setting_up.KEYS:
        assert await setups.key(1, name) == (False, setting_up.NOT_STARTED)
    await setups.start(1, "slack")
    assert await setups.key(2, "app_token") == (False, setting_up.NOT_STARTED)
    setups.end(1)
    assert await setups.key(1, "app_token") == (False, setting_up.NOT_STARTED)
    assert hands.taken == []


@pytest.mark.asyncio
async def test_slack_is_opened_where_the_app_is_made_or_among_the_apps_there_are():
    setups, hands, says, connect, _ = made()
    connect.rows = [slack_row()]
    ok, text = await setups.start(1, "slack")
    assert ok and text.startswith("Set Slack up yourself") and "browser_wait" in text
    assert hands.opened == [("slack", manifest.creation_url())] and says.handed == ["slack"]
    connect.rows = [slack_row("app_token")]
    ok, text = await setups.start(1, "slack")
    assert hands.opened[-1] == ("slack", manifest.apps_url()) and text.startswith(setting_up.SLACK_MADE)
    assert "User OAuth" not in text and "Install to Workspace" in text and "Generate Token" not in text
    connect.rows = [{**slack_row("app_token", "user_token", state="ok")}]
    assert await setups.start(1, "slack") == (True, "Slack is already connected.")


@pytest.mark.asyncio
async def test_the_keys_are_taken_from_one_app_and_from_no_other_site():
    setups, hands, _says, connect, _ = made()
    connect.rows = [slack_row()]
    await setups.start(1, "slack")
    connect.rows = [slack_row("app_token")]
    ok, text = await setups.key(1, "app_token")
    assert ok and text.startswith("Stored.") and "Install to Workspace" in text
    connect.rows = [slack_row("app_token", "user_token", state="ok")]
    ok, text = await setups.key(1, "user_token")
    assert (ok, text) == (True, "Stored. Slack is connected to “Acme”.")
    (first, into, where), (second, into2, where2) = hands.taken
    assert into == {"connection": "slack:w1", "name": "app_token"} and into2["name"] == "user_token"
    assert first == slack_setup.token_pattern(manifest.APP_TOKEN_PREFIX) and second != first
    for url in ("https://api.slack.com/apps/A0ACME1234/general", "https://app.slack.com/app-settings/T1/A0OTHER999/x"):
        assert re.search(where, url), url                 # any app of theirs, the first time
    assert re.search(where2, f"https://app.slack.com/app-settings/T1/{APP}/oauth")
    assert re.search(where2, f"https://api.slack.com/apps/{APP}/oauth")
    for url in ("https://app.slack.com/app-settings/T1/A0OTHER999/oauth", "https://api.slack.com/apps/A0OTHER999/oauth",
                f"https://evil.example/apps/{APP}/", f"https://api.slack.com.evil.example/apps/{APP}/",
                f"https://evil.example/?u=https://api.slack.com/apps/{APP}/"):
        assert not re.search(where2, url), url            # never another app, never another site


@pytest.mark.asyncio
@pytest.mark.parametrize("got, said", [
    ({"stored": False, "found": False}, setting_up.NO_KEY["app_token"]),
    ({"stored": False, "found": True, "why": "That token is not for this app."}, "That token is not for this app."),
])
async def test_a_key_that_is_not_there_is_said_in_a_sentence(got, said):
    setups, hands, _says, connect, _ = made()
    connect.rows = [slack_row()]
    await setups.start(1, "slack")
    hands.takes = got
    assert await setups.key(1, "app_token") == (False, said)


@pytest.mark.asyncio
async def test_a_slack_that_wants_an_administrator_is_said():
    setups, _hands, _says, connect, _ = made()
    connect.rows = [slack_row()]
    await setups.start(1, "slack")
    connect.rows = [slack_row("app_token", "user_token", state="blocked")]
    ok, text = await setups.key(1, "user_token")
    assert ok and text == f"Stored. {setting_up.SAY_WALL}"


@pytest.mark.asyncio
async def test_a_work_tool_is_added_and_its_own_page_opened():
    setups, hands, _says, connect, _ = made()
    connect.added = {"id": "mcp:linear", "state": "signin", "open": "https://linear.test/oauth/authorize?x=1"}
    ok, text = await setups.start(1, "linear")
    assert ok and "Allow" in text and hands.opened == [("linear", connect.added["open"])]
    assert connect.asked[0] == ("add_connection", {"service": "linear"})
    connect.added = {"id": "mcp:linear", "state": "ok"}
    assert await setups.start(1, "linear") == (True, "Linear is already connected.")
    connect.added = {"id": "mcp:linear", "state": "error", "note": "Linear would not answer."}
    assert await setups.start(1, "linear") == (False, "Linear would not answer.")


@pytest.mark.asyncio
async def test_what_the_hands_refuse_is_what_is_said():
    setups, hands, _says, connect, _ = made()
    connect.rows = [slack_row()]
    hands.refuses = "The user has the browser."
    assert await setups.start(1, "slack") == (False, "The user has the browser.")


@pytest.mark.asyncio
async def test_a_calendar_is_opened_at_its_settings_and_read_once_the_link_is_in():
    setups, hands, says, connect, agenda = made()
    ok, text = await setups.start(1, "google-calendar")
    assert ok and hands.opened == [("google-calendar", calendar_setup.PROVIDERS["google"].pages + "r/settings")]
    assert "Secret address" in text and "calendar:c1" in says.quiet
    hands.takes = {"stored": True}
    connect.rows = [{"id": "calendar:c1", "state": "ok", "name": "Work"}]
    ok, text = await setups.key(1, "link")
    assert (ok, text) == (True, "Your calendar “Work” is connected.")
    assert agenda.read == ["calendar:c1"] and "calendar:c1" not in says.quiet
    [(pattern, into, where)] = hands.taken
    assert pattern == calendar_setup.PROVIDERS["google"].link and into == {"connection": "calendar:c1", "name": "link"}
    assert await setups.key(1, "link") == (False, setting_up.NOT_STARTED)          # it is done


@pytest.mark.asyncio
async def test_outlook_is_the_one_open_already_else_the_work_one():
    setups, hands, *_ = made()
    await setups.start(1, "outlook-calendar")
    hands.tabs = [{"url": "https://outlook.live.com/calendar/0/view/week"}]
    await setups.start(1, "outlook-calendar")
    assert [url for _s, url in hands.opened] == [
        calendar_setup.PROVIDERS["outlook"].pages["outlook.office.com"] + "options/calendar/SharedCalendars",
        calendar_setup.PROVIDERS["outlook"].pages["outlook.live.com"] + "options/calendar/SharedCalendars"]


@pytest.mark.asyncio
async def test_a_link_that_could_not_be_read_is_said():
    setups, hands, says, connect, agenda = made()
    await setups.start(1, "google-calendar")
    connect.rows = [{"id": "calendar:c1", "state": "error", "note": "It was not a calendar."}]
    ok, text = await setups.key(1, "link")
    assert ok and "It was not a calendar." in text and agenda.read == []
    setups.end(1)
    assert "calendar:c1" not in says.quiet


@pytest.mark.asyncio
async def test_a_slack_that_works_is_left_alone_unless_another_workspace_is_asked_for():
    setups, hands, says, connect, _ = made()
    connect.rows = [slack_row(state="ok")]
    ok, text = await setups.start(1, "slack")
    assert ok and text == setting_up.ALREADY_SLACK.format(to=" to “Acme”")
    assert says.placed == [] and hands.opened == []
    says.cids["slack"] = "slack:w2"
    connect.rows = [slack_row(state="ok"), {"id": "slack:w2", "service": "slack", "state": "setup",
                                            "steps": [{"id": "create"}]}]
    ok, text = await setups.start(1, "slack", another=True)
    assert ok and hands.opened == [("slack", manifest.creation_url())] and says.placed == ["slack"]
    ok, text = await setups.start(1, "slack")                  # asked again after a sign-in: the same one goes on
    assert ok and len(hands.opened) == 2 and setups._going["slack"].cid == "slack:w2"


@pytest.mark.asyncio
@pytest.mark.parametrize("state", setting_up.BROKEN)
async def test_a_slack_that_stopped_working_is_given_both_keys_again(state):
    setups, hands, says, connect, _ = made()
    connect.rows = [slack_row(state=state)]
    ok, text = await setups.start(1, "slack")
    assert ok and hands.opened == [("slack", manifest.creation_url())] and "open that one instead" in text
    assert says.placed == [], "no second connection"
    ok, text = await setups.key(1, "app_token")
    assert ok and text == f"Stored. {setting_up.SLACK_REST['user_token']}"
    connect.rows = [slack_row(state="ok")]
    ok, text = await setups.key(1, "user_token")
    assert (ok, text) == (True, "Stored. Slack is connected to “Acme”.")


@pytest.mark.asyncio
async def test_a_workspace_that_stopped_working_is_repaired_while_another_works():
    setups, hands, says, connect, _ = made()
    stopped = {**slack_row(state="error"), "id": "slack:w2", "name": "Globex"}
    connect.rows = [slack_row(state="ok"), stopped]
    ok, text = await setups.start(1, "slack")
    assert ok and "new keys for the workspace “Globex”" in text, text
    assert says.placed == [] and hands.opened == [("slack", manifest.creation_url())]
    assert setups._going["slack"].cid == "slack:w2"


@pytest.mark.asyncio
async def test_a_second_workspace_can_be_asked_for_in_the_turn_the_first_was_connected_in():
    setups, hands, says, connect, _ = made()
    connect.rows = [slack_row()]
    await setups.start(1, "slack")
    connect.rows = [slack_row(state="ok")]
    assert await setups.start(1, "slack") == (True, "Slack is already connected.")
    says.cids["slack"] = "slack:w2"
    connect.rows = [slack_row(state="ok"), {"id": "slack:w2", "service": "slack", "state": "setup",
                                            "steps": [{"id": "create"}]}]
    ok, text = await setups.start(1, "slack", another=True)
    assert ok and text.startswith("Set Slack up yourself") and setups._going["slack"].cid == "slack:w2"


@pytest.mark.asyncio
async def test_a_second_workspace_is_not_given_the_first_ones_app():
    setups, hands, says, connect, _ = made()
    says.cids["slack"] = "slack:w2"
    connect.rows = [slack_row(state="ok"), {"id": "slack:w2", "service": "slack", "state": "setup",
                                            "name": "Slack", "steps": [{"id": "create"}]}]
    ok, text = await setups.start(1, "slack", another=True)
    assert ok and "“Acme” is connected with an app of its own" in text and "open that one instead" not in text, text
    connect.rows = [slack_row(state="ok"), {"id": "slack:w2", "service": "slack", "state": "setup", "name": "Slack",
                                            "steps": [{"id": "install"}, {"id": "user_token"}]}]
    ok, text = await setups.start(1, "slack")
    assert ok and hands.opened[-1][1] == manifest.apps_url() and "not the one of “Acme”" in text, text
    hands.takes = {"stored": True, "url": f"https://app.slack.com/app-settings/T1/{APP}/oauth"}
    connect.rows = [slack_row(state="ok"), {"id": "slack:w2", "service": "slack", "state": "ok", "name": "Acme"}]
    ok, text = await setups.key(1, "user_token")
    assert ok and text == setting_up.SLACK_SAME.format(name="Acme"), text


@pytest.mark.asyncio
async def test_an_app_they_deleted_is_made_again():
    setups, hands, says, connect, _ = made()
    connect.rows = [slack_row("app_token")]                     # the key that was seen, of an app that is gone
    ok, text = await setups.start(1, "slack")
    assert ok and "with gone true" in text and hands.opened[-1][1] == manifest.apps_url(), text
    ok, text = await setups.start(1, "slack", gone=True)
    assert ok and text.startswith("Set Slack up yourself") and hands.opened[-1][1] == manifest.creation_url(), text
    assert says.placed == ["slack"], "the same connection goes on"
    ok, text = await setups.key(1, "app_token")
    assert ok and text == f"Stored. {setting_up.SLACK_REST['user_token']}", text


@pytest.mark.asyncio
async def test_keys_that_slack_would_not_take_are_both_taken_again():
    setups, hands, _says, connect, _ = made()
    connect.rows = [slack_row()]
    await setups.start(1, "slack")
    connect.rows = [slack_row("app_token")]
    assert (await setups.key(1, "app_token"))[0]
    connect.rows = [slack_row(state="error")]
    ok, text = await setups.key(1, "user_token")
    assert ok and "would not take" in text, text
    ok, text = await setups.start(1, "slack")
    assert ok and text.startswith("Set Slack up yourself") and hands.opened[-1][1] == manifest.creation_url(), text
    ok, text = await setups.key(1, "app_token")
    assert ok and text == f"Stored. {setting_up.SLACK_REST['user_token']}"


@pytest.mark.asyncio
async def test_a_work_tool_whose_sign_in_failed_is_made_afresh():
    setups, hands, _says, connect, _ = made()
    states = [{"id": "mcp:linear", "state": "blocked", "note": "Linear was not allowed in time."},
              {"id": "mcp:linear", "state": "signin", "open": "https://linear.test/oauth/authorize?x=2"}]

    async def request(op, timeout, **args):
        connect.asked.append((op, args))
        return states.pop(0) if op == "add_connection" else {}
    setups.request = request
    ok, _text = await setups.start(1, "linear")
    assert ok and hands.opened == [("linear", "https://linear.test/oauth/authorize?x=2")]
    assert [op for op, _args in connect.asked] == ["add_connection", "remove_connection", "add_connection"]
    assert connect.asked[1][1] == {"id": "mcp:linear"}


@pytest.mark.asyncio
@pytest.mark.parametrize("service, day", [
    ("google-calendar", "https://calendar.google.com/calendar/r/day"),
    ("outlook-calendar", "https://outlook.office.com/calendar/view/day"),
])
async def test_a_calendar_that_hides_its_link_keeps_its_own_page(service, day):
    setups, hands, says, connect, _ = made()
    await setups.start(1, service)
    assert await setups.key(1, "page") == (False, setting_up.LINK_FIRST)
    hands.takes = {"stored": False, "found": False}
    assert await setups.key(1, "link") == (False, setting_up.NO_KEY["link"])
    ok, text = await setups.key(1, "page")
    provider = service.partition("-")[0]
    assert (ok, text) == (True, calendar_setup.PROVIDERS[provider].say_hidden)
    assert ("store_secret", {"connection": "calendar:c1", "name": "page", "value": day}) in connect.asked
    assert "calendar:c1" not in says.quiet and await setups.key(1, "page") == (False, setting_up.NOT_STARTED)


@pytest.mark.asyncio
async def test_a_page_that_is_connected_already_leaves_nothing_behind():
    setups, hands, says, connect, _ = made()
    says.begun = False
    await setups.start(1, "google-calendar")
    hands.takes = {"stored": False, "found": False}
    await setups.key(1, "link")
    connect.no = calendar_setup.ALREADY
    assert await setups.key(1, "page") == (True, calendar_setup.PROVIDERS["google"].say_held)
    assert ("remove_connection", {"id": "calendar:c1"}) in connect.asked and "calendar:c1" not in says.quiet


@pytest.mark.asyncio
@pytest.mark.parametrize("begun", [False, True])
async def test_a_calendar_that_is_connected_already_leaves_no_second_one(begun):
    setups, hands, says, connect, _ = made()
    says.begun = begun
    await setups.start(1, "google-calendar")
    await setups.start(1, "google-calendar")            # after a sign-in: what it made is still its own
    hands.takes = {"stored": False, "found": True, "why": calendar_setup.ALREADY}
    ok, text = await setups.key(1, "link")
    assert ok and text.startswith(calendar_setup.ALREADY)
    removed = ("remove_connection", {"id": "calendar:c1"}) in connect.asked
    assert removed is (not begun), "one that was there before this setup is not taken away"
    # Another calendar, chosen on the same page, goes in a connection of its own.
    hands.takes = {"stored": True}
    connect.rows = [{"id": "calendar:c1", "state": "ok", "name": "Work"}]
    assert await setups.key(1, "link") == (True, "Your calendar “Work” is connected.")


@pytest.mark.asyncio
async def test_a_published_outlook_calendar_says_who_can_read_it():
    setups, hands, _says, connect, _ = made()
    await setups.start(1, "outlook-calendar")
    hands.takes = {"stored": True}
    connect.rows = [{"id": "calendar:c1", "state": "ok", "name": "Work"}]
    ok, text = await setups.key(1, "link")
    assert ok and "anyone who has the private link can read it" in text


@pytest.mark.asyncio
async def test_the_end_of_a_turn_lets_go_of_what_it_was_setting_up():
    setups, hands, says, connect, _ = made()
    connect.rows = [slack_row()]
    await setups.start(1, "slack")
    await setups.start(1, "google-calendar")
    setups.end(2)                               # another turn's end changes nothing
    assert set(setups._going) == {"slack", CALENDAR}
    setups.end(1)
    assert setups._going == {} and "calendar:c1" not in says.quiet
    await asyncio.sleep(0)
