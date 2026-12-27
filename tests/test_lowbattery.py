"""The low battery warning: what `lowbattery.Warner` says for each reading, and the line agentd keeps above the pill."""

import asyncio
import json

import pytest
from test_agentd import _start

from bombadil import agentd, lowbattery, providers
from bombadil.lowbattery import Line, Warner

GONE = Warner.GONE


def said(warner: Warner, *readings) -> list:
    """Each reading is a percentage on battery, or (percentage, "plugged")."""
    return [warner.look(isinstance(r, tuple), r[0] if isinstance(r, tuple) else r) for r in readings]


def levels(got: list) -> list:
    """Each line as the level it was first said for: 10 or 5."""
    return [g if g in (None, GONE) else (5 if "Plug in now" in g.line else 10) for g in got]


def test_it_is_said_at_ten_and_again_at_five_and_no_more():
    assert levels(said(Warner(), 40, 11, 10, 9, 6, 5, 4, 3)) == [None, None, 10, None, None, 5, None, None]


def test_the_line_says_how_full_it_is():
    assert said(Warner(), 8) == [Line("Battery at 8%. Plug in the charger soon.", "error")]
    [line] = said(Warner(), 3)
    assert line.tone == "error" and line.line.startswith("Battery at 3%. Plug in now:")


def test_the_charger_takes_the_line_down_and_a_loose_plug_says_nothing_twice():
    w = Warner()
    assert levels(said(w, 9, (9, "plugged"), 9, (10, "plugged"), 11, 10)) == [10, GONE, None, None, None, None]
    assert levels(said(w, 5, (5, "plugged"), 5)) == [5, GONE, None]


def test_after_a_real_charge_both_levels_are_heard_again():
    w = Warner()
    said(w, 9, 4)
    assert levels(said(w, (4, "plugged"), (40, "plugged"), 10, 5)) == [GONE, None, 10, 5]


def test_a_charge_that_was_never_seen_takes_the_line_down():
    """Charged while it slept: the first reading after is on battery again, and full."""
    w = Warner()
    assert levels(said(w, 4, 100, 100, 60)) == [5, GONE, None, None]
    assert levels(said(w, 10)) == [10]


def test_no_battery_and_on_the_charger_say_nothing():
    assert said(Warner(), None, (3, "plugged"), (None, "plugged")) == [None, None, None]


@pytest.mark.asyncio
async def test_agentd_puts_the_line_above_the_pill_and_takes_it_down(home, tmp_path, monkeypatch):
    supplies = tmp_path / "sys/class/power_supply"
    for name, files in {"BAT0": {"type": "Battery", "capacity": "9", "status": "Discharging"},
                        "AC": {"type": "Mains", "online": "1"}}.items():
        (supplies / name).mkdir(parents=True)
        for key, value in files.items():
            (supplies / name / key).write_text(value + "\n")
    monkeypatch.setenv("BOMBADIL_SYS", str(tmp_path / "sys"))
    monkeypatch.setattr(lowbattery, "POLL", 0.02)
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots(), warn_battery=True)
    server, r, w = await _start(d)

    async def until(want):
        while True:
            msg = json.loads(await asyncio.wait_for(r.readline(), 5))
            if want(msg):
                return msg

    (supplies / "AC/online").write_text("0\n")      # the charger comes out, with 9% left
    shown = await until(lambda m: m.get("type") == "notice" and m.get("source") == "battery")
    assert shown["line"] == "Battery at 9%. Plug in the charger soon." and shown["tone"] == "error"
    assert shown["keep"] is True and not shown["actions"]      # said over a turn too, with nothing to press
    (supplies / "AC/online").write_text("1\n")
    await until(lambda m: m.get("type") == "notice_end" and m.get("id") == shown["id"])
    assert not d.notices.live()
    w.close()
    server.cancel()


def test_the_daemon_that_starts_on_the_computer_warns(home, monkeypatch):
    started: dict = {}

    class Daemon:
        socket_path = "none"

        def __init__(self, *_a, **kw):
            started.update(kw)

        async def serve(self):
            pass

        def end_signin_now(self):
            pass

    monkeypatch.delenv("CLAUDE_CODE_ENVIRONMENT_KIND", raising=False)
    monkeypatch.setattr(agentd, "AgentD", Daemon)
    monkeypatch.setattr(agentd, "_fix_home", list)
    monkeypatch.setattr(agentd.sysmap, "warm_unit_names", lambda: None)
    assert agentd.main([]) == 0
    assert started["warn_battery"] is True
