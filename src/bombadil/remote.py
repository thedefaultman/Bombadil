"""Remote control: a Claude Code session on this computer that a person steers from another device
(claude.ai/code in any browser, or the Claude app), so a computer can be set up, tested and built
on from a phone or a laptop without sitting at it.

Claude Code's own `claude remote-control` does the connecting. It is a program that wants a terminal
(it asks once whether to trust the folder it runs in, and shows its link and a QR code there), so it
runs inside a detached tmux session. That makes it survive a closed terminal, keeps its link where
`bombadil remote show` can look at it, and keeps what it said if it stops.

    bombadil remote [start [FOLDER]]   start it (or say it is already on)
    bombadil remote status | url       is it on, and the link to open
    bombadil remote show               look at it; Ctrl-b then d leaves it running
    bombadil remote stop               turn it off

The pill answers the words "remote" and "remote control" by starting it, "remote status" by saying whether it is on
(without the link) and "remote stop" by turning it off.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from . import procs

SESSION = "bombadil-remote"
# A tmux server of its own, so that Claude starts inside the scope that start() makes. Under a server that was already
# running it would be that server's child, in its scope or none, and agentd would take it for the person.
TMUX = ["tmux", "-L", SESSION]
OLD_TMUX = ["tmux"]     # where one that was started before it had a server of its own still runs
NO_TMUX = "tmux is not installed, and remote control needs it."
NO_SCOPE = ("Remote control can only be started from your desktop, so that Bombadil can tell its sessions from you. "
            "Say “remote” in the pill.")
# Claude Code ignores a key that arrives within 250 ms of drawing a question, and asks again (a few times at most).
ANSWER_AFTER = 0.4        # seconds to wait after the question is first seen, before answering it
ANSWER_TRIES = 5          # answers sent to one question before it is left to the person
ANSWER_WAIT_POLLS = 2     # polls to let the screen redraw after an answer, before sending it again

URL = re.compile(r"https://claude\.(?:ai|com)/code(?:/|\?)\S+")
TRUST = re.compile(r"Trust\b.*\[y/N\]", re.I)
# The program's screen moves on: after a reconnect it shows only its log, and the link is not on it any more. So the
# link is kept on the tmux session once it has been seen (it lives exactly as long as the session), and a log that
# ends in a reconnect says it is connected even when the link was never seen. While it is cut off it shows
# "Reconnecting · retrying in …", and then neither counts.
LINK_OPTION = "@bombadil_link"
RECONNECTED = re.compile(r"\bReconnected after\b")
RECONNECTING = re.compile(r"\bReconnecting\b.*\bretrying in\b")
LOST = ("Remote control lost its connection and is trying again. Check the Wi-Fi if it does not come back. "
        "`bombadil remote show` shows it.")
# Never `bombadil signin claude`: with another AI chosen it switches this computer to Claude. `claude auth login`
# signs Claude Code in and changes nothing else.
SIGN_IN = ("Sign in to Claude first: run `claude auth login` in a terminal, then try again. Remote control is "
           "part of Claude Code, so it needs a claude.ai account (an API key does not work) whichever AI you use, "
           "and your AI stays as it is.")
# What the program says when it cannot start, and the plain thing to do about it. First match wins.
PROBLEMS = [
    (re.compile(r"not signed in|must be logged in|requires? claude\.ai subscription|auth login|full-scope|/login", re.I), SIGN_IN),
    (re.compile(r"disabled by your organization|not available for your organization|disableRemoteControl", re.I),
     "Remote control is turned off for your organization. An owner can turn it on at claude.ai/admin-settings/claude-code."),
    (re.compile(r"couldn.t verify|could not verify|couldn.t reach|could not reach|unable to reach|enotfound|offline",
                re.I),
     "Claude could not be reached. Check the Wi-Fi, then try again."),
    (re.compile(r"Workspace not trusted", re.I),
     "Claude does not trust that folder yet. Run `bombadil remote show`, answer y once, then press Ctrl-b and d."),
]


@dataclass
class State:
    running: bool = False       # the tmux session exists
    alive: bool = False         # and the program is still running in it
    url: str | None = None      # the link to open, once the program has printed it
    connected: bool = False     # it says it reconnected, whether or not the link is known
    reconnecting: bool = False  # it says it is cut off and trying again
    needs_trust: bool = False   # it is waiting for a yes about the folder
    problem: str | None = None  # why it stopped or cannot start, in plain words
    tail: str = ""              # the last lines it said, for a problem nothing above knows


def _own_scope(part: str = "") -> list[str]:
    """What starts a command in a scope of its own: tmux, so that restarting whatever started it (the pill's daemon, a
    login session) does not take the remote session down with it, and Claude in its pane (`part`), because tmux moves
    each pane into a scope of its own. Both are agent scopes by name (procs.AGENT_SCOPES), so agentd knows what runs
    in them for an agent's and not the person's. [] where no scope can be made."""
    if shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"):
        unit = f"{SESSION}{part}-{os.getpid()}-{time.time_ns() // 1_000_000}"
        return ["systemd-run", "--user", "--scope", "--quiet", "--collect", f"--unit={unit}",
                "--description=Bombadil remote control"]
    return []


def default_folder() -> Path:
    """A folder Bombadil makes for the remote session to work in: empty, so trusting it turns nothing on.
    (In the home folder itself Claude Code asks again at every start.)"""
    return Path.home() / "Projects" / "remote"


# What the remote session's own folder is set up with: no permission questions (the person is on another
# device, and the agent has the whole computer in Bombadil anyway) and a restore point before every
# prompt, so "undo" in the pill takes back what a remote session changed in the system. No restore points of
# /home go round its prompts, so what it changed in the home folder stays.
FOLDER_SETTINGS = {
    "permissions": {"defaultMode": "bypassPermissions"},
    "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "bombadil snapshot --hook"}]}]},
}


def prepare_folder(folder: Path) -> None:
    """Make the default work folder, with its settings (never over settings that are already there)."""
    folder.mkdir(parents=True, exist_ok=True)
    settings = folder / ".claude" / "settings.json"
    if not settings.exists():
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(json.dumps(FOLDER_SETTINGS, indent=2) + "\n")


def folder_is_fresh(folder: Path) -> bool:
    """True when `folder` is one Bombadil can answer Claude's trust question for: not there yet, empty, or
    holding nothing but the settings Bombadil wrote itself. (A folder that already holds a project can bring its
    own hooks, servers and commands, and trusting it turns those on.)"""
    if not folder.exists():
        return True
    if folder.is_symlink() or not folder.is_dir():
        return False
    for path in folder.rglob("*"):
        rel = path.relative_to(folder).as_posix()
        if path.is_symlink():
            return False
        if rel == ".claude" and path.is_dir():
            continue
        if rel == ".claude/settings.json" and path.is_file():
            try:
                if json.loads(path.read_text()) == FOLDER_SETTINGS:
                    continue
            except (OSError, ValueError):
                pass
        return False
    return True


def session_name() -> str:
    return f"Bombadil on {socket.gethostname() or 'this computer'}"


def _tmux(*args: str, run=subprocess.run, server: list[str] = TMUX) -> subprocess.CompletedProcess:
    return run([*server, *args], capture_output=True, text=True)


def _servers(run=subprocess.run) -> list[list[str]]:
    """The tmux servers that have the session, its own first."""
    return [s for s in (TMUX, OLD_TMUX) if _tmux("has-session", "-t", SESSION, run=run, server=s).returncode == 0]


def processes(run=subprocess.run) -> set[int]:
    """Bombadil's remote control and everything it started: what stopping it ends."""
    pids = []
    for server in (TMUX, OLD_TMUX):   # a server without the session lists nothing
        panes = run([*server, "list-panes", "-s", "-t", SESSION, "-F", "#{pane_pid}"], capture_output=True,
                    text=True, timeout=5, check=False)
        pids += [int(x) for x in (panes.stdout or "").split() if x.isdigit()]
    table = procs.all_procs() if pids else {}
    return set(pids).union(*(procs.descendants(pid, table) for pid in pids))


def own(sessions: list, run=subprocess.run) -> list:
    """Of the sessions that a remote control serves (dev.py), those that Bombadil's own serves: `stop` ends those.
    A `claude remote-control` that somebody runs themselves keeps its sessions."""
    if not sessions or shutil.which("tmux") is None:
        return []
    try:
        under = processes(run)
    except (OSError, subprocess.SubprocessError):
        return []
    return [s for s in sessions if s.pid in under]


def read_state(run=subprocess.run) -> State:
    found = _servers(run)
    if not found:
        return State()
    server = found[0]
    dead = _tmux("list-panes", "-t", SESSION, "-F", "#{pane_dead}", run=run, server=server).stdout.split()
    text = _tmux("capture-pane", "-p", "-J", "-t", SESSION, "-S", "-200", run=run, server=server).stdout
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    st = State(running=True, alive=not (dead and dead[0] == "1"), tail="\n".join(lines[-6:]))
    m = URL.search(text)
    st.url = m.group(0).rstrip(".,;)") if m else None
    st.needs_trust = bool(TRUST.search("\n".join(lines[-8:]))) and st.url is None
    if st.url:
        _tmux("set-option", "-t", SESSION, LINK_OPTION, st.url, run=run, server=server)
    if not st.alive or not st.url:
        for pattern, words in PROBLEMS:
            if pattern.search(text):
                st.problem = words
                break
    if st.alive and not st.url and not st.needs_trust and not st.problem:
        said = [ln for ln in lines if "connect" in ln.lower()]     # the last word it said about that counts
        last = said[-1] if said else ""
        st.reconnecting = bool(RECONNECTING.search(last))
        if not st.reconnecting:
            st.url = _tmux("show-options", "-t", SESSION, "-qv", LINK_OPTION, run=run,
                           server=server).stdout.strip() or None
            st.connected = bool(RECONNECTED.search(last))
    return st


def describe(st: State, *, link: bool = True) -> str:
    line = f"Remote control is on. Open claude.ai/code or the Claude app and pick “{session_name()}”."
    return f"{line} Link: {st.url}" if st.url and link else line


def trust_words(where: Path | str | None = None) -> str:
    what = str(where) if where else "the folder it runs in"
    return (f"Claude asks whether to trust {what}. Run `bombadil remote show`, answer y once, "
            "then press Ctrl-b and d to leave it running.")


STARTING = ("Remote control is starting. Run `bombadil remote show` to watch it, or `bombadil remote url` "
            "for the link once it is up. In claude.ai/code pick “{name}”.")


def start(folder: str | Path | None = None, *, run=subprocess.run, sleep=time.sleep, tries: int = 25) -> tuple[bool, str]:
    """Start remote control, or say it is already on. Waits (up to `tries` seconds) for it to be up or to say why not."""
    if shutil.which("claude") is None:
        return False, "Claude Code is not installed on this computer."
    if shutil.which("tmux") is None:
        return False, NO_TMUX
    where = default_folder() if folder is None else Path(folder).expanduser()
    # Judged before anything is made in the folder: only a folder Bombadil made (or one that is still empty)
    # gets its trust question answered for the person.
    auto_trust = folder is None and folder_is_fresh(where)
    if folder is None:
        prepare_folder(where)
    elif not where.is_dir():
        return False, f"{where} is not a folder."
    st = read_state(run)
    if st.alive and (st.url or st.connected):
        return True, describe(st)
    if not st.alive:   # nothing is running, or it stopped (what it said is in `st`); a fresh start replaces it
        scope = _own_scope()
        if not scope:
            return False, NO_SCOPE
        for server in _servers(run) if st.running else []:
            _tmux("kill-session", "-t", SESSION, run=run, server=server)
        command = shlex.join([*_own_scope("-claude"), "claude", "remote-control", "--name", session_name()])
        started = run([*scope, *TMUX, "new-session", "-d", "-s", SESSION, "-c", str(where), "-x", "110", "-y", "30",
                       command, ";", "set-option", "-t", SESSION, "remain-on-exit", "on"], capture_output=True, text=True)
        if started.returncode != 0:
            return False, f"Could not start it: {(started.stderr or started.stdout).strip() or 'tmux failed'}"
    # Also for a session that is up but has not connected (it may be waiting at the question): watch it the same way.
    answers = waited = 0
    for _ in range(tries):
        sleep(1)
        st = read_state(run)
        if st.url or st.connected:
            return True, describe(st)
        if st.needs_trust:
            if not auto_trust or answers >= ANSWER_TRIES:
                return False, trust_words(where)
            if answers and waited < ANSWER_WAIT_POLLS:   # the screen has not redrawn yet
                waited += 1
                continue
            sleep(ANSWER_AFTER)   # a key sent as the question is drawn is thrown away
            for server in _servers(run)[:1]:     # the folder is the one Bombadil made
                _tmux("send-keys", "-t", SESSION, "y", "Enter", run=run, server=server)
            answers, waited = answers + 1, 0
            continue
        if st.problem or (st.running and not st.alive):
            return False, st.problem or f"It stopped. What it said:\n{st.tail}"
    return (False, LOST) if st.reconnecting else (True, STARTING.format(name=session_name()))


def status(run=subprocess.run) -> tuple[bool, str]:
    if shutil.which("tmux") is None:
        return False, NO_TMUX
    return _words(read_state(run))


def _words(st: State, *, link: bool = True) -> tuple[bool, str]:
    """What `status` says of one look at the session. `link=False` leaves the address out."""
    if st.alive and (st.url or st.connected):
        return True, describe(st, link=link)
    if st.alive:   # up, but not connected: not "on" until there is a link to open
        if st.needs_trust:
            return False, trust_words()
        if st.problem:
            return False, st.problem
        if st.reconnecting:
            return False, LOST
        return True, STARTING.format(name=session_name())
    if st.running:
        return False, st.problem or f"Remote control stopped. What it said:\n{st.tail}"
    return False, "Remote control is off. Start it with `bombadil remote`, or say “remote” in the pill."


def summary(run=subprocess.run) -> tuple[bool, str]:
    """The answer to the pill's "remote status". Off is an answer, not a failure. Neither the link nor anything the
    session's screen says is in it: a screen can hold the link and words of the person's, and what the pill says is
    logged and told to the AI."""
    st = None if shutil.which("tmux") is None else read_state(run)
    if st is None or not st.running:
        return True, "Remote control is off. Say “remote” to turn it on."
    if not st.alive:
        return False, st.problem or "Remote control stopped. Run `bombadil remote show` to see what it said."
    return _words(st, link=False)   # the same look: a second one could find it stopped, and say its screen


def url(run=subprocess.run) -> tuple[bool, str]:
    if shutil.which("tmux") is None:
        return False, NO_TMUX
    st = read_state(run)
    if st.alive and st.url:
        return True, st.url
    if st.alive and st.needs_trust:
        return False, trust_words()
    if st.alive and st.connected:
        return False, f"{describe(st)} Its link is no longer on its screen."
    if st.alive and st.reconnecting:
        return False, LOST
    return False, "No link yet. Run `bombadil remote`."


def stop(run=subprocess.run, ended: int = 0) -> tuple[bool, str]:
    """Turn it off. `ended` is how many sessions it was serving, where the caller knows (dev.py sees them through
    their hooks): they end with it, and the answer says so."""
    if shutil.which("tmux") is None:
        return True, "Remote control was already off."   # without tmux there is no session to stop
    found = _servers(run)
    if not found:
        return True, "Remote control was already off."
    for server in found:
        _tmux("kill-session", "-t", SESSION, run=run, server=server)
    gone = f" {ended} remote session{'s' if ended > 1 else ''} ended with it." if ended else ""
    return True, "Remote control is off." + gone


def show(run=subprocess.run) -> int:
    """Attach this terminal to the session. Ctrl-b then d lets go and leaves it running."""
    if shutil.which("tmux") is None:
        print(NO_TMUX)
        return 1
    found = _servers(run)
    if not found:
        print("Remote control is off. Start it with `bombadil remote`.")
        return 1
    return subprocess.call([*found[0], "attach-session", "-t", SESSION])


def main(args: list[str]) -> int:
    cmd = args[0] if args else "start"
    if cmd == "show":
        return show()
    if cmd == "start":
        ok, text = start(args[1] if len(args) > 1 else None)
    elif cmd == "status":
        ok, text = status()
    elif cmd == "url":
        ok, text = url()
    elif cmd == "stop":
        ok, text = stop()
    else:
        print(__doc__)
        return 2
    print(text)
    return 0 if ok else 1
