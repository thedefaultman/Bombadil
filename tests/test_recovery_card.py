"""agentd's side of the way back: the recovery key card (only the bar gets the key) and the line after a start
that went back. The key command and agentd are stand-ins."""

import asyncio
import json
import subprocess
from types import SimpleNamespace

import pytest

from bombadil import recovery_card
from bombadil.notices import Notices
from bombadil.recovery_card import KeyCard, Recovered

KEY = "-".join(["cbdefghi"] * 8)
NEW = "-".join(["vutrnlkj"] * 8)


class Voice:
    def __init__(self, *bars):
        self.bars = {b: None for b in bars}


class Agentd:
    def __init__(self, *bars):
        self.voice = Voice(*bars)
        self.sent: list[tuple] = []
        self.events: list[dict] = []
        self.told: list[str] = []
        self.person = True
        self.tasks: list[asyncio.Task] = []
        self.notices = Notices()

    async def _send(self, writer, msg):
        self.sent.append((writer, msg))

    async def event(self, kind, **fields):
        self.events.append({"kind": kind, **fields})

    async def _persons(self, writer):
        return self.person

    def _background(self, coro):
        task = asyncio.ensure_future(coro)
        self.tasks.append(task)
        return task

    def _tell(self, note):
        self.told.append(note)

    async def settle(self):
        while self.tasks:
            await self.tasks.pop()


class Keys:
    """What `sudo -n bombadil-recovery-key` answers."""

    def __init__(self, *, encrypted=True, pending=True):
        self.encrypted, self.key = encrypted, KEY if pending else ""
        self.ran: list[str] = []
        self.fails: set[str] = set()

    def __call__(self, op):
        self.ran.append(op)
        done = lambda out="", rc=0, err="": subprocess.CompletedProcess(["x"], rc, out, err)
        if op in self.fails:
            return done(rc=1, err="Run this with sudo.")
        if op == "status":
            return done(json.dumps({"encrypted": self.encrypted, "pending": bool(self.key)}))
        if op == "show":
            return done(json.dumps({"key": self.key, "qr": ["1"]} if self.key else {}))
        if op == "saved":
            self.key = ""
            return done()
        self.key = NEW
        return done(json.dumps({"key": NEW, "qr": ["1"]}))


def card(agentd, keys):
    return KeyCard(agentd, runner=keys, delay=0)


def keys_sent(agentd):
    return [msg["key"] for _, msg in agentd.sent if msg["type"] == "recovery_key"]


async def bar_connects(c, agentd, writer="bar"):
    await c.on_bar(writer)
    await agentd.settle()


@pytest.mark.asyncio
async def test_a_bar_is_offered_the_key_and_the_key_reaches_nothing_else():
    agentd, keys = Agentd("bar"), Keys()
    c = card(agentd, keys)
    await bar_connects(c, agentd)
    assert agentd.sent == [("bar", {"type": "recovery_key", "card": 1, "key": KEY, "qr": ["1"], "again": False})]
    assert agentd.events == [] and agentd.told == [] and agentd.notices.live() == []
    # A bar that reconnects gets the same card, without the key being read again.
    await bar_connects(c, agentd, "bar")
    assert len(agentd.sent) == 2 and keys.ran.count("show") == 1


@pytest.mark.asyncio
async def test_nothing_is_offered_once_saved_or_where_the_disk_is_not_encrypted():
    for keys in (Keys(pending=False), Keys(encrypted=False, pending=False)):
        agentd = Agentd("bar")
        await bar_connects(card(agentd, keys), agentd)
        assert agentd.sent == [] and keys.ran == ["status"]


@pytest.mark.asyncio
async def test_i_saved_it_deletes_the_copy_and_takes_the_card_away():
    agentd, keys = Agentd("bar"), Keys()
    c = card(agentd, keys)
    await bar_connects(c, agentd)
    await c.handle("recovery_saved", "bar", 1)
    assert keys.key == "" and keys_sent(agentd) == [KEY, None]
    assert agentd.events[-1]["text"] == recovery_card.SAVED and agentd.events[-1]["ok"]
    await c.handle("recovery_saved", "bar", 1)   # a second press finds no card
    assert keys.ran.count("saved") == 1


@pytest.mark.asyncio
async def test_a_copy_that_cannot_be_deleted_keeps_the_card_and_says_so():
    agentd, keys = Agentd("bar"), Keys()
    c = card(agentd, keys)
    await bar_connects(c, agentd)
    keys.fails.add("saved")
    await c.handle("recovery_saved", "bar", 1)
    assert agentd.sent[-1][1]["problem"] and agentd.sent[-1][1]["key"] == KEY and keys.key == KEY


@pytest.mark.asyncio
async def test_later_puts_it_away_until_the_next_start_and_keeps_the_key():
    agentd, keys = Agentd("bar"), Keys()
    c = card(agentd, keys)
    await bar_connects(c, agentd)
    await c.handle("recovery_later", "bar", 1)
    await bar_connects(c, agentd)
    assert keys_sent(agentd) == [KEY, None] and keys.key == KEY and "saved" not in keys.ran


@pytest.mark.parametrize("writer, person", [("tool", True), ("bar", False)])
@pytest.mark.asyncio
async def test_only_the_persons_press_on_the_bar_counts(writer, person):
    agentd, keys = Agentd("bar"), Keys()
    c = card(agentd, keys)
    await bar_connects(c, agentd)
    agentd.person = person
    await c.handle("recovery_saved", writer, 1)
    assert keys.key == KEY and keys_sent(agentd) == [KEY]


@pytest.mark.asyncio
async def test_new_recovery_key_makes_one_and_shows_it():
    agentd, keys = Agentd("bar"), Keys(pending=False)
    ok, text = await card(agentd, keys).word("newkey")
    assert ok and "old one no longer opens" in text and NEW not in text
    assert agentd.sent[-1][1] == {"type": "recovery_key", "card": 1, "key": NEW, "qr": ["1"], "again": True}


@pytest.mark.asyncio
async def test_recovery_key_shows_a_pending_one_and_says_so_when_saved_or_unencrypted():
    agentd, keys = Agentd("bar"), Keys()
    ok, text = await card(agentd, keys).word("showkey")
    assert ok and keys_sent(agentd) == [KEY] and KEY not in text
    assert await card(Agentd("bar"), Keys(pending=False)).word("showkey") == (True, recovery_card.ALREADY_SAVED)
    assert await card(Agentd("bar"), Keys(encrypted=False, pending=False)).word("showkey") == (
        True, recovery_card.NOT_ENCRYPTED)


@pytest.mark.asyncio
async def test_a_key_that_cannot_be_made_says_why():
    agentd, keys = Agentd("bar"), Keys()
    keys.fails.add("new")
    assert await card(agentd, keys).word("newkey") == (False, "Run this with sudo.")
    assert agentd.sent == []


@pytest.mark.asyncio
async def test_off_an_installed_system_there_is_nothing_to_offer(monkeypatch):
    monkeypatch.setattr(recovery_card.shutil, "which", lambda name: None)
    agentd = Agentd("bar")
    c = KeyCard(agentd, delay=0)
    await c.on_bar("bar")
    assert agentd.tasks == [] and await c.word("newkey") == (False, recovery_card.NOT_HERE)


# -- the line after a start that went back ----------------------------------------------------------------------

def note(tmp_path, **more):
    path = tmp_path / "note.json"
    path.write_text(json.dumps({"id": "boot-7", "ok": True, "auto": True, "kind": "change",
                                "label": "install nvidia-open", "when": "", "undone": ["install nvidia-open"], **more}))
    return path


def test_a_start_that_went_back_is_said_until_the_person_puts_it_away(tmp_path):
    agentd = Agentd()
    r = Recovered(agentd, note(tmp_path), tmp_path / "seen")
    r.say()
    [notice] = agentd.notices.live()
    assert notice["line"].startswith("Bombadil did not start, so it went back to before “install nvidia-open”.")
    assert notice["tone"] == "ask"
    assert "bombadil-rollback undone" in agentd.told[0] and "“install nvidia-open”" in agentd.told[0]

    r.notice_ended(notice["id"], room=True)      # it only made room: said again at the next start
    assert Recovered(agentd, note(tmp_path), tmp_path / "seen").note() is not None
    r.say()
    last = agentd.notices.live()[-1]
    r.notice_ended(last["id"], room=False)       # the person put it away
    assert Recovered(agentd, note(tmp_path), tmp_path / "seen").note() is None
    assert Recovered(agentd, note(tmp_path, id="boot-8"), tmp_path / "seen").note() is not None


def test_the_line_comes_back_after_making_room_for_other_lines(tmp_path):
    agentd = Agentd()
    r = Recovered(agentd, note(tmp_path), tmp_path / "seen")
    agentd.notices.emit = lambda m: m["type"] == "notice_end" and r.notice_ended(m["id"], bool(m.get("room")))
    r.say()
    others = [agentd.notices.post("autopilot", f"routine {i} failed", "error", keep=True)
              for i in range(agentd.notices.limit)]
    assert not [n for n in agentd.notices.live() if n["source"] == "recovery"]
    agentd.notices.dismiss(others[-1])          # the person puts one of the others away
    [back] = [n for n in agentd.notices.live() if n["source"] == "recovery"]
    assert "went back to before" in back["line"] and len(agentd.told) == 1
    assert back["at"] == r._at                  # not news: it keeps the time it came about
    assert not (tmp_path / "seen").exists()
    agentd.notices.dismiss(back["id"])
    assert (tmp_path / "seen").read_text() == "boot-7\n"


def test_with_no_note_or_a_broken_one_nothing_is_said(tmp_path):
    agentd = Agentd()
    Recovered(agentd, tmp_path / "none", tmp_path / "seen").say()
    (tmp_path / "bad").write_text("{")
    Recovered(agentd, tmp_path / "bad", tmp_path / "seen").say()
    assert agentd.notices.live() == [] and agentd.told == []


@pytest.mark.asyncio
async def test_a_press_on_the_old_card_does_not_delete_the_key_made_meanwhile():
    agentd, keys = Agentd("bar"), Keys()
    c = card(agentd, keys)
    await bar_connects(c, agentd)
    old = c.up["card"]
    await c.word("newkey")
    await c.handle("recovery_saved", "bar", old)   # pressed on the card the new one replaced
    assert keys.key == NEW and "saved" not in keys.ran and c.up["key"] == NEW


@pytest.mark.asyncio
async def test_during_a_turn_the_line_says_the_card_comes_when_it_ends():
    agentd, keys = Agentd("bar"), Keys()
    agentd.current = 3
    ok, text = await card(agentd, keys).word("showkey")
    assert ok and text == "Your recovery key is on the card when this turn ends."


@pytest.mark.asyncio
@pytest.mark.parametrize("who", ["agent", "person"])
async def test_a_process_of_a_turn_gets_no_key_and_makes_none_over_the_socket(home, monkeypatch, who):
    from pathlib import Path

    from bombadil import agentd as daemon_module
    from bombadil import procs, providers

    scope = Path("/sys/fs/cgroup/user.slice/bombadil-turn-1-2-3.scope") if who == "agent" else None
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: scope)
    d = daemon_module.AgentD(providers.Fake("x"), daemon_module._NoSnapshots())
    keys = Keys()
    d.keycard = KeyCard(d, runner=keys, delay=0)
    server = asyncio.create_task(d.serve())
    for _ in range(100):
        if d.socket_path.exists():
            break
        await asyncio.sleep(0.05)
    reader, writer = await asyncio.open_unix_connection(str(d.socket_path), limit=1 << 22)
    seen = []

    async def read():
        while line := await reader.readline():
            seen.append(json.loads(line))

    reading = asyncio.create_task(read())
    for msg in ({"type": "bar"}, {"type": "local", "action": "newkey"}, {"type": "local", "action": "showkey"}):
        writer.write((json.dumps(msg) + "\n").encode())
    await writer.drain()
    for _ in range(40):
        await asyncio.sleep(0.05)
        if who == "person" and any(m.get("type") == "recovery_key" for m in seen):
            break
    got = [m["key"] for m in seen if m.get("type") == "recovery_key"]
    assert "new" not in keys.ran   # no socket message makes a key, whoever sends it
    assert got == ([] if who == "agent" else [KEY])
    reading.cancel()
    writer.close()
    server.cancel()


@pytest.mark.asyncio
async def test_while_the_browser_is_the_persons_the_line_says_when_the_card_comes():
    agentd, keys = Agentd("bar"), Keys()
    agentd.hands = SimpleNamespace(wheel={"on": True})
    ok, text = await card(agentd, keys).word("showkey")
    assert ok and text == "Your recovery key is on the card when you are done with the browser."
