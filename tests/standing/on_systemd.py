#!/usr/bin/env python3
"""Promises, watchers and routines on a real systemd: real units, a real agentd (with the Fake provider) and a real folder.

    python3 tests/standing/on_systemd.py        in a session of a user whose `systemctl --user` works; about a minute

pytest has a stand-in for systemd (tests/test_standing.py), so this is the check that systemd does what the units
ask of it: fire at a time, catch up with one that went by, notice a file, look every so often, stay quiet while
paused, and leave nothing behind. It uses folders of its own and unit names of its own, which it removes. To run it
in a container, see docs/architecture/autopilot.md, "Tests"."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
tmp = Path(tempfile.mkdtemp(prefix=".bombadil-standing-", dir=Path.home()))      # /tmp may refuse to run a script
os.environ.update(BOMBADIL_STATE=str(tmp / "state"), BOMBADIL_RUNTIME=str(tmp / "run"), BOMBADIL_VITALS="0",
                  BOMBADIL_TIPS="0")
from bombadil import agentd, procs, providers
from bombadil.standing import Standing

PREFIX = f"Selftest {os.getpid()}"


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, check=False)


class Agentd:
    """One life of agentd, and a bar that listens to it."""

    async def __aenter__(self):
        self.d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
        self.server = asyncio.create_task(self.d.serve())
        while not self.d.socket_path.exists():
            await asyncio.sleep(0.05)
        self.r, self.w = await asyncio.open_unix_connection(str(self.d.socket_path), limit=1 << 24)
        return self

    async def __aexit__(self, *_):
        self.w.close()
        self.server.cancel()
        await asyncio.gather(self.server, return_exceptions=True)

    async def line(self, words, within):
        """Wait for a notice with these words in it; how long that took."""
        began = time.monotonic()
        async with asyncio.timeout(within):
            while True:
                m = json.loads(await self.r.readline())
                if m.get("type") == "notice" and words in m["line"]:
                    return time.monotonic() - began, m

    async def quiet(self, words, seconds):
        try:
            _, m = await self.line(words, seconds)
        except TimeoutError:
            return
        raise AssertionError(f"said, and should not have: {m['line']}")


def ok(what, took=None):
    print(f"ok  {what}" + (f" ({took:.1f} s)" if took is not None else ""), flush=True)


async def main():
    kept = Standing()
    folder = tmp / "Downloads"
    folder.mkdir()
    flag = tmp / "flag"

    def add(kind, title, say, **kw):
        return kept.add(kind, f"{PREFIX} {title}", say, **kw).item
    async with Agentd() as a:
        at = await asyncio.to_thread(add, "promise", "time", "It is time", at="+4s")
        took, _ = await a.line("It is time", 12)
        ok("a time comes", took)
        assert kept.get(at.name) is None and not list(kept.units.glob(f"bombadil-{at.name}.*"))
        log = tmp / "log"
        files = await asyncio.to_thread(add, "watch", "files", "{out} landed", path=f"{folder}/*.pdf",
                                        run=f"(grep ^0:: /proc/self/cgroup; printf '%s\\n' \"$OUT\") > '{log}'")
        await asyncio.sleep(1.5)
        (folder / "photo.jpg").write_text("x")
        await a.quiet("photo", 3)
        (folder / "one  two's.pdf").write_text("x")
        took, _ = await a.line("one two's.pdf landed", 10)
        ok("a file lands, and one of another kind says nothing", took)
        while not (log.exists() and log.read_text().endswith(".pdf\n")):
            await asyncio.sleep(0.1)
        group, out = log.read_text().splitlines()
        assert out == f"{folder}/one  two's.pdf", out
        assert Path(group).name.startswith(procs.AGENT_SCOPES), group       # its doing is never taken for the person's
        ok("its command gets the path, and runs as the agent's")
        whole, size, inbox, all_ = tmp / "whole.iso", tmp / "size", tmp / "in", tmp / "all"
        inbox.mkdir()
        await asyncio.to_thread(add, "promise", "whole", "The ISO is whole", path=str(whole),
                                run=f"stat -c %s \"$OUT\" > '{size}'")
        one = await asyncio.to_thread(add, "watch", "inbox", "{out} is in", path=str(inbox),
                                run=f"printf '%s\n' \"$OUT\" >> '{all_}'")
        await asyncio.sleep(1.5)

        async def download():
            with whole.open("w") as f:                 # nothing is told while it is written, or while it stalls
                for pause in (1, 1, 1, 1, 1, 1, 1, 4):
                    f.write("x")
                    f.flush()
                    await asyncio.sleep(pause)
            return time.monotonic()
        task = asyncio.create_task(download())
        for n, gap in (("a", 0.0), ("b", 2.1), ("c", 0.6)):      # systemd starts nothing for what lands while it runs
            await asyncio.sleep(gap)
            (inbox / n).write_text("x")
        await asyncio.sleep(1)
        (inbox / "d.crdownload").write_text("x")
        await asyncio.sleep(0.06)
        (inbox / "d.crdownload").rename(inbox / "d")
        began = time.monotonic()
        async with asyncio.timeout(15):
            while not all_.exists() or {Path(x).name for x in all_.read_text().splitlines()} != set("abcd"):
                await asyncio.sleep(0.1)
        ok("files that land close after one another are all told", time.monotonic() - began)
        await asyncio.to_thread(kept.remove, one.name)
        ended = await task
        async with asyncio.timeout(12):
            while not (size.exists() and size.read_text()):
                await asyncio.sleep(0.1)
        assert size.read_text() == "8\n", size.read_text()
        ok("a slow download is told when it is whole", time.monotonic() - ended)
        said = tmp / "said"
        await asyncio.to_thread(a.d.jobs.start, "Reloaded", f"echo \"$(basename '{tmp}') 100%\" > '{said}'", seconds=2)
        systemctl("daemon-reload")                     # as every promise that is kept or let go does
        async with asyncio.timeout(15):
            while not (said.exists() and said.read_text()):
                await asyncio.sleep(0.1)
        assert said.read_text() == f"{tmp.name} 100%\n", said.read_text()
        ok("a timer's command is the same after systemd reloads")
        times = [time.strftime("*-*-* %H:%M:%S", time.localtime(time.time() + n)) for n in (5, 6)]
        nightly = await asyncio.to_thread(lambda: kept.add_routine(
            f"{PREFIX} nightly", times[0], run=f"grep ^0:: /proc/self/cgroup; echo \"It is $(basename '{tmp}')\"",
            exact=True, tell=True))
        waits = await asyncio.to_thread(kept.add_routine, f"{PREFIX} waits", times[1], run="echo x")
        took, _ = await a.line(f"It is {tmp.name}", 15)
        ran = kept.get(nightly.name)
        assert ran.ok is True and ran.result == f"It is {tmp.name}" and not ran.waits, ran
        ok("a routine runs as a turn at its time, and says what it did", took)
        async with asyncio.timeout(10):
            while not kept.get(waits.name).waits:
                await asyncio.sleep(0.1)
        await asyncio.sleep(1)
        assert kept.get(waits.name).ok is None and kept.next_times()[waits.name] > time.time() + 80_000
        ok("one that waits for the person to go is due, and does not run")
        look = tmp / "look"
        up = await asyncio.to_thread(add, "promise", "flag", "The flag is up", every=15,
                                     check=f"grep ^0:: /proc/self/cgroup >> '{look}'; [ -e '{flag}' ]")
        missed = await asyncio.to_thread(add, "promise", "missed", "I was off", at="+6s")
        timer = f"bombadil-{missed.name}.timer"
        systemctl("stop", timer)                       # the machine goes off before its time
    (folder / "two.pdf").write_text("x")               # agentd is not there, and the units are
    flag.touch()
    await asyncio.sleep(6)
    systemctl("start", timer)                          # and is on again after it
    await asyncio.sleep(1)
    async with Agentd() as a:
        await a.line("two.pdf landed", 5)
        ok("what came true while agentd was away is said when it starts")
        if not any("I was off" in n["line"] for n in a.d.notices.live()):
            await a.line("I was off", 5)
        ok("a time that went by while the timer was off is caught up with")
        if not any("The flag is up" in n["line"] for n in a.d.notices.live()):
            took, _ = await a.line("The flag is up", 30)
        ok("a check every 15 seconds finds it", took)
        groups = {Path(x).name for x in look.read_text().split()}
        assert groups == {f"bombadil-{up.name}.service", f"bombadil-{up.name}-first.service"}, groups
        await asyncio.to_thread(kept.pause, files.name)
        (folder / "three.pdf").write_text("x")
        await a.quiet("three.pdf", 3)
        await asyncio.to_thread(kept.resume, files.name)
        await a.quiet("three.pdf", 3)
        (folder / "four.pdf").write_text("x")
        took, _ = await a.line("four.pdf landed", 10)
        ok("a pause is quiet, and a resume tells only what is new", took)
        for item in (files, nightly, waits):
            await asyncio.to_thread(kept.remove, item.name)
        left = [str(p) for p in kept.units.rglob("*selftest-" + str(os.getpid()) + "*")]
        assert not left and not list(kept.state.glob("*-selftest-*")), left
        failed = systemctl("--failed", "--no-legend", "--plain").stdout
        assert f"selftest-{os.getpid()}" not in failed, failed
        ok("nothing is left behind")


if __name__ == "__main__":
    try:
        asyncio.run(asyncio.wait_for(main(), 110))
    finally:
        k = Standing()
        for item in k.items():
            if item.title.startswith(PREFIX):
                k.remove(item.name)
        subprocess.run(["rm", "-rf", "--", str(tmp)], check=False)
