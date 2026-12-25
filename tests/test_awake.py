"""The machine stays awake while something works (src/bombadil/awake.py, and where agentd calls it), against a made-up
systemd-inhibit that is really run and really holds a file for as long as the real one would hold sleep off."""

import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_jobs import Systemd
from test_lock import SLEEP, Machine, slept

from bombadil import agentd, awake, dev, providers
from bombadil.jobs import Jobs

ROOT = Path(__file__).resolve().parents[1]
BOTH, ONE = "sleep:handle-lid-switch", "sleep"

# It holds while its command runs, as systemd-inhibit does: a file in $FAKE/held, named for what and by whom.
INHIBIT = r"""#!/bin/bash
echo "$*" >>"$FAKE/asked"
[[ -e $FAKE/refuse ]] && { echo "Access denied" >&2; exit 1; }
while [[ $1 == --* ]]; do [[ $1 == --what=* ]] && what=${1#--what=}; shift; done
: >"$FAKE/held/$what@$$"
"$@"
/bin/rm -f "$FAKE/held/$what@$$"
"""


class Logind:
    def __init__(self, at, sys_root):
        self.at, self.sys = at, sys_root
        (at / "held").mkdir(parents=True)

    @property
    def held(self):
        return sorted(p.name.split("@")[0] for p in (self.at / "held").iterdir())

    @property
    def asked(self):
        path = self.at / "asked"
        return path.read_text().splitlines() if path.exists() else []

    def plug(self, online):
        ac = self.sys / "class/power_supply/AC"
        ac.mkdir(parents=True, exist_ok=True)
        (ac / "type").write_text("Mains\n")
        (ac / "online").write_text(f"{int(online)}\n")
        battery = self.sys / "class/power_supply/BAT0"
        battery.mkdir(exist_ok=True)
        (battery / "type").write_text("Battery\n")
        (battery / "status").write_text("Discharging\n")

    async def until(self, want, seconds=5.0):
        end = time.monotonic() + seconds
        while self.held != want:
            assert time.monotonic() < end, (self.held, want, self.asked)
            await asyncio.sleep(0.01)


@pytest.fixture
def logind(tmp_path, monkeypatch):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "systemd-inhibit").write_text(INHIBIT)
    (bin_ / "systemd-inhibit").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE", str(tmp_path / "logind"))
    monkeypatch.setenv("BOMBADIL_SYS", str(tmp_path / "sys"))
    out = Logind(tmp_path / "logind", tmp_path / "sys")
    out.plug(True)
    return out


class Work:
    """Something that works, or not."""
    def __init__(self, busy=False):
        self.busy = busy

    def __call__(self):
        return self.busy


# -- holding -----------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sleep_is_held_off_while_something_works_and_nothing_runs_at_rest(logind):
    work = Work()
    a = awake.Awake(work, linger=0.05)
    before = asyncio.all_tasks()
    a.look()
    await asyncio.sleep(0.1)
    assert logind.asked == [] and asyncio.all_tasks() == before
    work.busy = True
    a.look()
    await logind.until([BOTH])
    [asked] = logind.asked
    assert asked.startswith(f"--what={BOTH} --mode=block --who=Bombadil --why=")
    for _ in range(20):
        a.look()        # (a turn says many things while it works)
        await asyncio.sleep(0)
    work.busy = False
    a.look()
    await logind.until([])
    await asyncio.sleep(0.1)
    assert asyncio.all_tasks() == before, "a timer still runs at rest"
    assert len(logind.asked) == 1
    work.busy = True
    a.look()
    await logind.until([BOTH])
    a.close()
    await logind.until([])


@pytest.mark.asyncio
async def test_on_battery_the_lid_is_left_alone_and_a_change_of_power_swaps_the_two(logind):
    logind.plug(False)
    a = awake.Awake(Work(True), poll=0.05)
    a.look()
    await logind.until([ONE])
    logind.plug(True)
    await logind.until([BOTH])
    logind.plug(False)
    seen = set()
    end = time.monotonic() + 5
    while logind.held != [ONE] and time.monotonic() < end:
        seen.add(tuple(logind.held))
        await asyncio.sleep(0.001)
    assert logind.held == [ONE] and () not in seen, "for a moment nothing was held, and a closed lid would have slept"
    asked = len(logind.asked)
    await asyncio.sleep(0.3)
    assert len(logind.asked) == asked == 3, "asked again although the power did not change"
    a.close()


@pytest.mark.asyncio
async def test_work_that_follows_work_leaves_no_gap(logind):
    # A waiting turn starts as one ends: with a closed lid logind would sleep between the two.
    work = Work(True)
    a = awake.Awake(work, linger=0.4)
    a.look()
    await logind.until([BOTH])
    for _ in range(3):
        work.busy = False
        a.look()
        for _ in range(10):
            await asyncio.sleep(0.01)
            assert logind.held == [BOTH]
        work.busy = True
        a.look()
        await asyncio.sleep(0.05)
    assert len(logind.asked) == 1
    work.busy = False
    a.look()
    ended = time.monotonic()
    a.look()
    await logind.until([])
    assert 0.3 < time.monotonic() - ended < 3
    a.close()


def test_a_killed_agentd_lets_the_machine_sleep(logind, tmp_path):
    script = tmp_path / "holds.py"
    script.write_text("import asyncio\nfrom bombadil.awake import Awake\n"
                      "async def main():\n    Awake(lambda: True).look()\n    await asyncio.sleep(60)\n"
                      "asyncio.run(main())\n")
    p = subprocess.Popen([sys.executable, str(script)], env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    try:
        asyncio.run(logind.until([BOTH], 20))
    finally:
        p.send_signal(signal.SIGKILL)
        p.wait()
    asyncio.run(logind.until([]))


@pytest.mark.asyncio
async def test_an_inhibitor_that_dies_is_taken_again(logind):
    a = awake.Awake(Work(True), poll=0.05)
    a.look()
    await logind.until([BOTH])
    [name] = os.listdir(logind.at / "held")
    os.kill(int(name.split("@")[1]), signal.SIGKILL)
    (logind.at / "held" / name).unlink()
    await logind.until([BOTH])
    assert len(logind.asked) == 2
    a.close()


@pytest.mark.asyncio
async def test_a_refusal_is_said_once_and_not_asked_for_ever(logind, capsys):
    (logind.at / "refuse").write_text("")
    work = Work(True)
    a = awake.Awake(work, poll=0.01, linger=0.01)
    a.look()
    for _ in range(30):
        await asyncio.sleep(0.01)
        a.look()
    assert len(logind.asked) == awake.TRIES
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "Access denied" in err
    # The next piece of work asks again: the refusal may have been the moment's.
    work.busy = False
    a.look()
    await asyncio.sleep(0.1)
    (logind.at / "refuse").unlink()
    work.busy = True
    a.look()
    await logind.until([BOTH])
    a.close()


@pytest.mark.asyncio
async def test_a_machine_that_is_short_of_memory_for_a_moment_is_held_awake_later(logind, monkeypatch):
    start, refused = asyncio.create_subprocess_exec, []

    async def full(*args, **kw):
        if not refused:
            refused.append(args[0])
            raise OSError(12, "Cannot allocate memory")
        return await start(*args, **kw)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", full)
    a = awake.Awake(Work(True), poll=0.05)
    a.look()
    await logind.until([BOTH])
    assert refused == ["systemd-inhibit"]
    a.close()


@pytest.mark.asyncio
async def test_a_machine_without_systemd_inhibit_is_left_alone_quietly(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH", str(tmp_path))
    looks = []
    a = awake.Awake(lambda: looks.append(1) or True)
    a.look()
    await asyncio.sleep(0.1)
    seen = len(looks)
    a.look()
    await asyncio.sleep(0.05)
    assert capsys.readouterr().err == "" and len(looks) == seen, "it was tried again"
    a.close()


@pytest.mark.asyncio
async def test_switched_off_it_never_even_asks_what_works(logind):
    a = awake.Awake(lambda: pytest.fail("asked"), on=False)
    a.look()
    a.close()


# -- the power ---------------------------------------------------------------------------------------------------------

BATTERY = {"type": "Battery", "scope": "System"}


@pytest.mark.parametrize("supplies, external", [
    ({}, True),                                                                         # a desktop computer
    ({"mouse": {"type": "Battery", "scope": "Device", "status": "Discharging"}}, True),   # ... with a wireless mouse
    ({"BAT0": {**BATTERY, "status": "Discharging"}, "AC": {"type": "Mains", "online": 0}}, False),
    ({"BAT0": {**BATTERY, "status": "Charging"}, "AC": {"type": "Mains", "online": 1}}, True),
    ({"BAT0": {**BATTERY, "status": "Discharging"}, "AC": {"type": "Mains", "online": 1}}, True),   # a weak charger
    ({"BAT0": {**BATTERY, "status": "Discharging"}, "ucsi1": {"type": "USB", "online": 0, "scope": "System"},
      "ucsi2": {"type": "USB", "online": 1, "scope": "System"}}, True),
    ({"BAT0": {**BATTERY, "status": "Charging"}, "pd": {"type": "USB_PD", "online": 1}}, True),
    ({"BAT0": {**BATTERY, "status": "Discharging"}, "phone": {"type": "USB", "online": 1, "scope": "Device"}}, False),
    ({"BAT0": {**BATTERY, "status": "Not charging"}, "AC": {"type": "Mains", "online": 0}}, False),
    ({"BAT0": {**BATTERY, "status": "Charging"}}, True),                                 # no adapter listed at all
    ({"BAT0": {**BATTERY, "status": "Full"}}, True),
    ({"BAT0": {**BATTERY, "status": "Discharging"}}, False),
    ({"BAT0": {**BATTERY, "status": "Unknown"}}, False),
    ({"BAT0": {**BATTERY, "status": "Discharging"}, "odd": {"type": "Mains"}}, False),    # says nothing about itself
])
def test_external_power_and_bombadil_sleep_reads_it_the_same_way(tmp_path, supplies, external):
    machine = Machine(tmp_path)
    for name, values in supplies.items():
        machine.supply(name, **values)
    assert awake.external_power(machine.sys) is external
    # The script in bash: by itself it sleeps on battery and nowhere else.
    machine.run(SLEEP, "--idle", rc=1 if external and any(v.get("scope") == "System" and v["type"] == "Battery"
                                                          for v in supplies.values()) else 0)
    assert bool(slept(machine)) is not external


@pytest.mark.parametrize("supplies, left", [
    ({}, None),
    ({"AC": {"type": "Mains", "online": 1}}, None),
    ({"BAT0": {"type": "Battery", "capacity": 6}}, 6),
    ({"BAT0": {"type": "Battery", "status": "Discharging"}}, None),
    ({"mouse": {"type": "Battery", "scope": "Device", "capacity": 3}}, None),
    # Two are one to the person: a full small one beside an empty large one is not half full.
    ({"BAT0": {"type": "Battery", "capacity": 100, "energy_now": 20, "energy_full": 20},
      "BAT1": {"type": "Battery", "capacity": 0, "energy_now": 0, "energy_full": 80}}, 20),
    ({"BAT0": {"type": "Battery", "capacity": 30}, "BAT1": {"type": "Battery", "capacity": 10}}, 20),
])
def test_how_full_the_batteries_are(tmp_path, supplies, left):
    machine = Machine(tmp_path)
    for name, values in supplies.items():
        machine.supply(name, **values)
    assert awake.battery_left(machine.sys) == left


# -- what works --------------------------------------------------------------------------------------------------------

def row(kind="job", state="running", deadline=None):
    return {"kind": kind, "state": state, "deadline": deadline}


def test_a_running_job_works_and_a_finished_one_does_not():
    assert awake.jobs_work([row(state="done"), row()]) and awake.jobs_work([row("watch")])
    assert not awake.jobs_work([]) and not awake.jobs_work([row(state="done"), row(state="failed")])


def test_a_timer_counts_in_its_last_hour_only():
    # Until tomorrow morning nothing is at work: that laptop may sleep.
    assert not awake.jobs_work([row("timer", deadline=1000 + awake.TIMER_SOON + 1)], now=1000)
    assert awake.jobs_work([row("timer", deadline=1000 + awake.TIMER_SOON)], now=1000)
    assert awake.jobs_work([row("timer", deadline=900)], now=1000), "it is up and about to ring"


def test_only_a_session_at_work_counts():
    def sessions(**one):
        return SimpleNamespace(lock=threading.RLock(), sessions={"x": dev.Session("p", "r", "claude", "/", **one)})
    assert awake.sessions_work(sessions(state="working"))
    for state in ("idle", "asked", "done", "failed", "asleep", "ended"):
        assert not awake.sessions_work(sessions(state=state)), state
    assert not awake.sessions_work(sessions(state="working", alive=False))


# -- in agentd ---------------------------------------------------------------------------------------------------------

@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})
    monkeypatch.setattr(agentd, "Awake", lambda busy, on: awake.Awake(busy, on=on, linger=0.05))


async def serving(d):
    task = asyncio.create_task(d.serve())
    for _ in range(250):
        if d.socket_path.exists() and d.access != "checking":
            break
        await asyncio.sleep(0.02)
    return task


async def stop(d, task, logind):
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    await logind.until([])


class Slow(providers.Fake):
    """A provider whose turn lasts until the file it waits for is there."""
    def __init__(self, until):
        super().__init__("x")
        self.until = until

    def command(self, turn, workdir):
        return ["sh", "-c", f"while [ ! -e {self.until} ]; do sleep 0.02; done; echo done"]


@pytest.mark.asyncio
async def test_a_turn_keeps_the_machine_awake_and_its_end_lets_go(home, logind, quick):
    d = agentd.AgentD(Slow(home / "over"), agentd._NoSnapshots(), stay_awake=True)
    task = await serving(d)
    await asyncio.sleep(0.1)
    assert logind.asked == [], "at rest nothing is held"
    _, w = await asyncio.open_unix_connection(str(d.socket_path))
    w.write(json.dumps({"type": "prompt", "text": "write me a book"}).encode() + b"\n")
    await logind.until([BOTH])
    (home / "over").write_text("")
    await logind.until([])
    w.close()
    await stop(d, task, logind)


@pytest.mark.asyncio
async def test_a_job_keeps_the_machine_awake_also_when_agentd_was_started_again(home, logind, quick, monkeypatch,
                                                                                tmp_path):
    monkeypatch.setattr(agentd, "JOBS_POLL", 0.05)
    monkeypatch.setattr(agentd, "JOBS_DEBOUNCE", 0.01)
    systemd = Systemd()
    jobs = Jobs(tmp_path / "jobs", systemd)
    jobs.start("batch", "make all")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots(), jobs=Jobs(tmp_path / "jobs", systemd),
                      stay_awake=True)
    task = await serving(d)
    await logind.until([BOTH])
    [job] = d._jobs_last["jobs"]
    await d._jobs_stop(job["id"])
    await logind.until([])
    assert not any(r["state"] == "running" for r in d._jobs_last["jobs"])
    await stop(d, task, logind)


@pytest.mark.asyncio
async def test_a_coding_session_keeps_the_machine_awake_only_while_it_works(home, logind, quick):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots(), stay_awake=True)
    task = await serving(d)
    about = {"tool": "claude", "session_id": "abc", "cwd": str(home), "pid": os.getpid()}
    d.dev.signal({"event": "SessionStart", **about})
    await asyncio.sleep(0.2)
    assert logind.asked == [], "a session that waits for its person is not work"
    d.dev.signal({"event": "UserPromptSubmit", "text": "fix the tests", **about})
    await logind.until([BOTH])
    d.dev.signal({"event": "PreToolUse", "tool_name": "AskUserQuestion", "text": "Which one?", **about})
    await logind.until([])
    d.dev.signal({"event": "UserPromptSubmit", "text": "the first", **about})
    await logind.until([BOTH])
    d.dev.signal({"event": "Stop", "text": "Done.", **about})
    await logind.until([])
    await stop(d, task, logind)


@pytest.mark.asyncio
async def test_agentd_that_stops_lets_go(home, logind, quick):
    d = agentd.AgentD(Slow(home / "over"), agentd._NoSnapshots(), stay_awake=True)
    task = await serving(d)
    d.current = 7
    d.awake.look()
    await logind.until([BOTH])
    await stop(d, task, logind)
    d.awake.look()      # (what still runs beside the server may say so once more)
    await asyncio.sleep(0.2)
    assert logind.held == []


@pytest.mark.asyncio
async def test_only_the_real_daemon_holds_anything(home, logind):
    # An AgentD that a test or a tool makes must not keep the machine it runs on awake.
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    d.current = 7
    d.awake.look()
    await asyncio.sleep(0.1)
    assert logind.asked == []
    made = re.findall(r"\bAgentD\(provider, [^()]*\)", Path(agentd.__file__).read_text())
    assert len(made) == 1 and "stay_awake=True" in made[0], "main() turns it on"
