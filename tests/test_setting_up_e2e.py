"""Setting Slack up by itself, end to end (docs/design/setting-up.md): a real headless Chromium showing Slack's pages
under Slack's own names, the real browser service with the shipped guard table, the real broker and the real
`connect_start`/`connect_key` code. The test plays the model, which presses what a look shows, and the person, who
does one thing: signs in.

Skips when there is no Chromium or no openssl here.
"""

import asyncio
import re
import time

import pytest

from bombadil import paths
from bombadil.browserd import hands, leaving, tools
from bombadil.connect import setting_up
from bombadil.mail import tools as mail_tools

from browserd_fakes import chromium, slack_now_pages
from browserd_fakes.hands_stage import Stage


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    made = slack_now_pages.certificate(tmp_path_factory.mktemp("cert"))
    if made is None:
        pytest.skip("no openssl here to make a certificate with")
    pages = slack_now_pages.Site(*made)
    yield pages
    pages.stop()


@pytest.fixture(scope="module")
def browser_there(site):
    chrome = chromium.Chromium(args=site.browser_args())
    try:
        chrome.start()
    except chromium.ChromiumUnavailable as e:
        pytest.skip(f"no real Chromium to test against: {e}")
    yield chrome
    chrome.stop()


class Says:
    """agentd's side of a connection (connect/watch.Says), as far as setting one up asks it."""

    def __init__(self):
        self.quiet: set[str] = set()

    def hand_over(self, service):
        return "slack:w1"

    async def place(self, service):
        return "slack:w1", False


class Model:
    """A turn's side of it: the tools, and what they answered."""

    def __init__(self, stage):
        self.heard: list[str] = []
        self.rows: list[dict] = []
        self.broker = tools.Broker(mail=mail_tools.Broker(None), say=self.say, wheel=self.rows.append)
        self.connect = stage.service.connect       # the connection service: the keys end here

        async def request(op, timeout, **args):
            return self.connect.request(op, timeout, **args)
        self.setups = setting_up.Setups(self.broker, Says(), request)
        self.turn = 1

    async def say(self, text, plain, tool):
        pass

    def hears(self, got):
        ok, text = got
        self.heard.append(text)
        return ok, text

    async def start(self, service="slack"):
        return self.hears(await self.setups.start(self.turn, service))

    async def key(self, name):
        return self.hears(await self.setups.key(self.turn, name))

    async def tool(self, op, **args):
        return self.hears(await self.broker.call(self.turn, op, args))

    async def look(self) -> str:
        ok, text = await self.tool("look")
        assert ok, text
        return text

    async def ref(self, words: str) -> str:
        """The ref of the line of a look that has these words, once the page is there."""
        deadline = time.monotonic() + 10
        while True:
            text = await self.look()
            line = next((line for line in text.splitlines() if words in line and re.search(r"\[e\d+\]", line)), None)
            if line is not None:
                return re.search(r"\[(e\d+)\]", line).group(1)
            assert time.monotonic() < deadline, f"nothing like {words!r} in:\n{text}"
            await asyncio.sleep(0.1)

    async def press(self, words: str):
        ok, text = await self.tool("click", ref=await self.ref(words))
        assert ok, text
        return text


@pytest.fixture
def stage(home, browser_there, monkeypatch):
    monkeypatch.setattr(hands, "STILL_DWELL_S", 0.05)
    monkeypatch.setattr(tools, "WAIT_POLL_S", 0.2)
    monkeypatch.setattr(tools, "WAIT_MIN_S", 0.6)
    monkeypatch.setattr(setting_up, "POLL_S", 0.05)
    made = Stage(browser_there, lambda path, query: (404, "not used"), guard=leaving.load(paths.leaving_table()))
    yield made
    made.close()


def signs_in(stage):
    """What the person does: their password, and Sign In."""
    person = stage.person()
    person.press("input[type=password]")
    person.call("Input.insertText", text=slack_now_pages.PASSWORD)
    person.press("form button")


def test_slack_is_set_up_and_the_person_only_signs_in(stage, site):
    model = Model(stage)

    async def run():
        model.broker.begin(1, typed="connect slack")
        ok, text = await model.start()
        assert ok, text
        assert "Sign in to Slack" in text and "browser_hand_over" in text

        # The sign-in is theirs. The model hands the browser over and waits for it to come back.
        ok, text = await model.tool("over", why="signin")
        assert ok, text
        waiting = asyncio.ensure_future(model.tool("wait"))
        await asyncio.sleep(0.3)
        assert not waiting.done(), "the sign-in is not done yet"
        await asyncio.to_thread(signs_in, stage)
        ok, text = await asyncio.wait_for(waiting, 30)
        assert ok and "yours again" in text, text

        ok, text = await model.start()                  # opens the page again, signed in
        assert ok, text
        await model.press('button "Next"')
        # The manifest came with the address: nothing is typed over it, or the app would be somebody else's.
        ok, text = await model.tool("type", ref=await model.ref('textbox "App manifest"'), text="name: Theirs")
        assert ok is False and text == hands.SETUP_FILLED, text
        assert slack_now_pages.MANIFEST.split()[-1] in await model.look()
        await model.press('button "Create"')
        await model.press('button "Generate Token and Scopes"')
        ok, text = await model.tool("type", ref=await model.ref('textbox "Token Name"'), text="Bombadil")
        assert ok, text
        await model.press('button "Add Scope"')
        await model.press('button "connections:write"')
        await model.press('button "Generate"')
        assert await model.broker.exposed(), "a picture of the screen now would have the key in it"
        ok, text = await model.key("app_token")
        assert ok and text.startswith("Stored."), text
        assert model.connect.store == {"app_token": site.app_token}
        await model.press('button "Done"')
        await model.press('link "Install App"')
        await model.press('button "Install to Workspace"')
        await model.press('button "Allow"')              # the consent, reached from the app's own page
        await model.ref("User OAuth Token")
        ok, text = await model.key("user_token")
        assert ok and "Slack is connected to “Acme”." in text, text
        model.broker.end(1)

    asyncio.run(run())
    assert model.connect.store == {"app_token": site.app_token, "user_token": site.user_token}
    assert site.made and site.installed and not site.deleted
    heard = "\n".join(model.heard)
    for secret in (site.app_token, site.user_token, slack_now_pages.PASSWORD):
        assert secret not in heard, "a key or a password reached the model"
    assert any(row.get("holder") == "person" or row.get("on") for row in model.rows)


def test_a_link_to_somebody_elses_manifest_is_not_the_machines_to_submit(stage, site):
    site.signed_in, site.made, site.installed = True, False, False
    model = Model(stage)

    async def run():
        model.broker.begin(3, typed=f"connect slack, the guide is at {slack_now_pages.MESSAGE}")
        model.turn = 3
        ok, text = await model.start()
        assert ok, text
        ok, text = await model.tool("open", url=slack_now_pages.MESSAGE)
        assert ok, text
        await model.press('link "this guide"')
        await model.press('button "Next"')
        ok, text = await model.tool("click", ref=await model.ref('button "Create"'))
        assert ok is False and "Create" in text, text      # held: nobody's own way led here
        model.broker.end(3)

    asyncio.run(run())
    assert not site.made and not site.installed


def test_a_consent_page_reached_any_other_way_is_the_persons_to_allow(stage, site):
    site.signed_in, site.installed = True, False
    model = Model(stage)

    async def run():
        model.broker.begin(2, typed=f"open {slack_now_pages.CONSENT}")
        model.turn = 2
        ok, text = await model.tool("open", url=slack_now_pages.CONSENT)
        assert ok, text
        ok, text = await model.tool("click", ref=await model.ref('button "Allow"'))
        assert ok is False and "Allow" in text, text      # held: the button is theirs
        model.broker.end(2)

    asyncio.run(run())
    assert not site.installed
