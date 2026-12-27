"""agentd's socket file: how anybody new finds it. Something may delete it while agentd runs (a test run once did,
and the self-check then found an agent that did not answer), and a second agentd must not take it away."""

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_agentd import _client, _start

from bombadil import agentd, providers


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})
    monkeypatch.setattr(agentd, "APPS_POLL", 0.05)     # the socket is looked at with the apps
    monkeypatch.setattr(agentd, "LOCK_WAIT", 0.2)


def _agent():
    return agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())


async def _pong(r, w, wait=5.0) -> bool:
    w.write(b'{"type": "ping"}\n')
    await w.drain()
    while True:
        line = await asyncio.wait_for(r.readline(), wait)
        if not line:
            return False
        if json.loads(line).get("type") == "pong":
            return True


async def _new_client_is_answered(path) -> bool:
    """A client that connects now gets agentd. (Until it listens again, the path may lead nowhere, or to whatever
    else was put there, which never answers.)"""
    for _ in range(50):
        try:
            r, w = await _client(path)
            try:
                if await _pong(r, w, wait=0.2):
                    return True
            finally:
                w.close()
        except (OSError, TimeoutError):
            pass
        await asyncio.sleep(0.02)
    return False


def _answers(path) -> bool:
    s = socket.socket(socket.AF_UNIX)
    try:
        s.connect(str(path))
        return True
    except OSError:
        return False
    finally:
        s.close()


async def _end(server, w):
    w.close()     # up to Python 3.12 a server that closes waits for its clients to leave first
    server.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(server, 5)


@pytest.mark.asyncio
async def test_a_deleted_socket_is_listened_on_again_and_the_bar_stays_connected(home):
    d = _agent()
    server, r, w = await _start(d)
    for gone in ("the socket", "the socket", "the folder"):
        if gone == "the folder":
            shutil.rmtree(d.socket_path.parent)
        else:
            d.socket_path.unlink()
        assert await _new_client_is_answered(d.socket_path), gone
        assert await _pong(r, w), gone           # the bar's old connection lives on
    await _end(server, w)
    assert not _answers(d.socket_path)   # and none of its sockets is left answering


@pytest.mark.asyncio
async def test_something_else_put_at_the_path_is_taken_back(home):
    d = _agent()
    server, r, w = await _start(d)
    squatter = socket.socket(socket.AF_UNIX)
    for what in ("another listener", "a plain file"):
        d.socket_path.unlink()
        if what == "another listener":
            squatter.bind(str(d.socket_path))
            squatter.listen(5)
        else:
            d.socket_path.write_text("junk")
        assert await _new_client_is_answered(d.socket_path), what
    squatter.close()
    assert await _pong(r, w)
    await _end(server, w)


@pytest.mark.asyncio
async def test_a_second_agentd_is_refused_and_leaves_the_socket_alone(home):
    d = _agent()
    server, r, w = await _start(d)
    before = os.stat(d.socket_path).st_ino
    with pytest.raises(agentd.AlreadyRunning):
        await _agent().serve()
    assert os.stat(d.socket_path).st_ino == before and await _pong(r, w)
    await _end(server, w)
    # And the one that leaves lets go of it: the next start is not refused.
    server, r, w = await _start(_agent())
    assert await _pong(r, w)
    await _end(server, w)


def test_a_second_process_exits_and_a_start_after_a_kill_is_not_refused(home):
    env = {**os.environ, "BOMBADIL_PROVIDER": "fake"}
    (home / "run").mkdir(exist_ok=True)
    exe = Path(__file__).resolve().parents[1] / "bin" / "agentd"
    sock = home / "run" / "agentd.sock"
    started = []

    def spawn():
        started.append(subprocess.Popen([sys.executable, str(exe)], env=env, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE))
        return started[-1]

    def up():
        for _ in range(600):
            if _answers(sock):
                return True
            time.sleep(0.05)
        return False

    try:
        first = spawn()
        assert up()
        second = spawn()
        assert second.wait(60) == 1
        assert b"another agentd is already running" in second.stderr.read()
        assert _answers(sock) and first.poll() is None
        first.kill()                  # a crash: the lock goes with the process
        first.wait(10)
        third = spawn()
        assert up()
        time.sleep(0.5)
        assert third.poll() is None
        third.terminate()
        assert third.wait(10) == 0
    finally:
        for p in started:
            if p.poll() is None:
                p.kill()
                p.wait(10)
            p.stderr.close()
