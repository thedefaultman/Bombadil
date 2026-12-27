"""The quick settings card's messages: the daemon's side. controls.py has its own tests (test_controls.py)."""

import asyncio
import json

import pytest
from test_agentd import Spy, _ask, _client, _start

from bombadil import agentd, paths


@pytest.fixture(autouse=True)
def no_machine_captures(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})


class Machine:
    """Stands in for controls.Controls: keeps what it was asked and answers plainly."""

    def __init__(self):
        self.asked = []

    def read(self, section="quick", scan=False):
        self.asked.append(("read", section, scan))
        return {"section": section, "volume": {"available": True, "value": 40, "muted": False}}

    def after(self, key, section="quick"):
        self.asked.append(("after", key, section))
        return {"volume": {"available": True, "value": 55, "muted": False}}

    def set(self, key, value, screen=""):
        self.asked.append(("set", key, value, screen))
        return (False, "No sound output found.") if value == 99 else (True, "")

    def connect(self, ssid, password=None):
        self.asked.append(("connect", ssid, password))
        return False, "That password did not work.", True

    def disconnect(self):
        self.asked.append(("disconnect",))
        return True, ""

    def forget(self, ssid):
        self.asked.append(("forget", ssid))
        return True, ""


async def _send(w, msg):
    w.write((json.dumps(msg) + "\n").encode())
    await w.drain()


async def _heard(r, pred):
    while True:
        msg = json.loads(await asyncio.wait_for(r.readline(), 5))
        if pred(msg):
            return msg


def settings(msg):
    return msg.get("type") == "settings"


@pytest.mark.asyncio
async def test_the_card_reads_and_changes_with_no_model(home):
    d = agentd.AgentD(Spy([]), agentd._NoSnapshots())
    d.controls = Machine()
    server, r, w = await _start(d)
    try:
        await _send(w, {"type": "settings", "op": "get", "section": "sound"})
        got = await _heard(r, settings)
        assert got["op"] == "state" and got["section"] == "sound" and got["volume"]["value"] == 40 and "did" not in got
        await _send(w, {"type": "settings", "op": "set", "key": "volume", "value": 55, "section": "sound"})
        got = await _heard(r, settings)
        assert got["did"] == "volume" and got["ok"] is True and got["volume"]["value"] == 55
        await _send(w, {"type": "settings", "op": "set", "key": "volume", "value": 99, "section": "sound"})
        got = await _heard(r, settings)
        assert got["ok"] is False and got["text"] == "No sound output found."
        await _send(w, {"type": "settings", "op": "get", "section": "elsewhere", "scan": "yes"})
        assert (await _heard(r, settings))["section"] == "quick"
        assert ("read", "quick", False) in d.controls.asked
        assert d.controls.asked[1] == ("set", "volume", 55, "")
    finally:
        server.cancel()


@pytest.mark.asyncio
async def test_a_password_goes_to_the_machine_and_nowhere_else(home, capsys):
    d = agentd.AgentD(Spy([]), agentd._NoSnapshots())
    d.controls = Machine()
    server, r, w = await _start(d)
    r2, w2 = await _client(d.socket_path)
    try:
        await _send(w, {"type": "settings", "op": "connect", "ssid": "Acme", "password": "very-secret-pass"})
        got = await _heard(r, settings)
        assert got["did"] == "connect" and got["need_password"] is True and got["ssid"] == "Acme"
        assert "very-secret-pass" not in json.dumps(got)
        assert ("connect", "Acme", "very-secret-pass") in d.controls.asked
        await _send(w, {"type": "settings", "op": "connect", "ssid": "Acme", "password": 42})
        await _heard(r, settings)
        assert d.controls.asked[-2] == ("connect", "Acme", None)        # (not words: taken for none)
        log = paths.turns_log()
        assert not log.exists() or "very-secret-pass" not in log.read_text()
        said = capsys.readouterr()
        assert "very-secret-pass" not in said.out + said.err
    finally:
        server.cancel()
        w2.close()


@pytest.mark.asyncio
async def test_a_word_opens_the_card_at_its_part_on_every_bar(home):
    d = agentd.AgentD(Spy([]), agentd._NoSnapshots())
    d.controls = Machine()
    server, r, w = await _start(d)
    r2, w2 = await _client(d.socket_path)
    try:
        for word, section in (("settings", "quick"), ("display", "display"), ("power settings", "power")):
            await _ask(w, word)
            got = await _heard(r2, settings)
            assert got == {"type": "settings", "op": "open", "section": section}, word
    finally:
        server.cancel()
        w2.close()
