"""Stop means stop: end a turn and everything it started, sudo'd commands included.

Each turn's CLI runs in its own systemd user scope when the session has a user manager,
so every process it starts stays findable in one cgroup, even ones that daemonized or
were reparented. Without systemd (dev machines, tests) the turn is the CLI's process tree.

Windows the turn opened (the browser, the terminal, an app) are yours now, so Stop leaves
them and their children alone. Everything else first gets SIGINT: the CLI saves the
conversation and sudo relays it to its command. Whatever is left gets SIGTERM, then
SIGKILL. Processes owned by root cannot be signalled by the user, so those without a sudo
to relay go through `sudo -n kill`; the agent has passwordless sudo on Bombadil.

pacman is the exception. Killed mid-package it leaves files on disk that its database
does not know about, and the next install fails. While it is still looking or downloading,
it gets SIGINT alone: Stop freezes the rest of the turn (so the agent cannot start it
again), interrupts pacman, waits for it, and only then stops everything else. Once it has
started installing (pacman.log shows a hook or the transaction) it is not interrupted at
all: the hooks before an install already remove files, the kernel image among them, that
only the hooks after it make again, so stopping there can leave a computer that does not
start. Stop waits for it to finish, then stops the rest. pacman and its hooks never get
SIGINT during an install, nor SIGTERM or SIGKILL at any time. If pacman left its lock
behind, it is removed so the next install does not fail with "unable to lock database".
"""

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

PROC = Path("/proc")
CGROUP_ROOT = Path("/sys/fs/cgroup")
# The windows a turn may open; they and their children survive Stop. Matched on whole
# arguments, so a script that merely mentions one of them is not spared.
PROTECTED_ARGS = ("--class=bombadil-browser", "--app-id=bombadil-terminal", "--app-id=bombadil-details")
PACMAN_LOCK = Path("/var/lib/pacman/db.lck")
SHELLS = ("sh", "bash", "dash", "zsh", "fish")
PACMAN_LOG = Path("/var/log/pacman.log")
# What changes the system and must run to its end: nothing that ends a program for the person ends one of these.
INSTALLERS = frozenset({"pacman", "pacstrap", "bombadil-install"})
# The reason bombadil-install gives systemd-inhibit while it writes to the disk (`stay_awake`).
INSTALL_REASON = "Bombadil is being installed"
# The socket of the tmux session bombadil-install moves into when a person starts it (`held_session`).
INSTALL_SESSION = "installer"


@dataclass
class Proc:
    pid: int
    ppid: int
    uid: int
    start: int         # start time in clock ticks: tells a reused pid apart
    comm: str
    cmdline: str       # argv joined with NUL, as /proc has it
    pgrp: int = 0      # process group


def read(pid: int, root: Path | None = None) -> Proc | None:
    d = (root or PROC) / str(pid)
    try:
        stat = (d / "stat").read_text()
        cmd = (d / "cmdline").read_bytes().rstrip(b"\0").decode(errors="replace")
        status = (d / "status").read_text()
    except (OSError, ValueError):
        return None
    # comm is in parentheses and may itself contain spaces and parentheses.
    comm = stat[stat.index("(") + 1: stat.rindex(")")]
    fields = stat[stat.rindex(")") + 2:].split()
    uid = next((int(line.split()[1]) for line in status.splitlines() if line.startswith("Uid:")), -1)
    return Proc(pid, int(fields[1]), uid, int(fields[19]), comm, cmd, int(fields[2]))


def all_procs(root: Path | None = None) -> dict[int, Proc]:
    out = {}
    for d in (root or PROC).iterdir():
        if d.name.isdigit():
            p = read(int(d.name), root)
            if p is not None:
                out[p.pid] = p
    return out


def descendants(root: int, procs: dict[int, Proc]) -> set[int]:
    children: dict[int, list[int]] = {}
    for p in procs.values():
        children.setdefault(p.ppid, []).append(p.pid)
    out, todo = set(), [root]
    while todo:
        pid = todo.pop()
        for c in children.get(pid, []):
            if c not in out:
                out.add(c)
                todo.append(c)
    return out


# The units an agent's work runs in: a turn of the machine's own agent, a coding session (dev.py), a background job or
# timer (jobs.py), the check of a promise or a watcher with what it starts (standing.py), and remote control with the
# sessions it serves (remote.py). All are the agent's hands, not the person's, so what only the person does (a press
# on a card, a chip on a notice, words typed in the pill) is refused to a process in any of them.
REMOTE_TMUX = "bombadil-remote"   # the tmux server of Bombadil's remote control (remote.SESSION)
AGENT_SCOPES = ("bombadil-turn-", "bombadil-dev-", "bombadil-job-", "bombadil-timer-", "bombadil-promise-",
                "bombadil-watch-", "bombadil-routine-", "bombadil-remote-")


def started_at(p: Proc) -> float:
    """When the process started, as a clock time."""
    try:
        boot = next(int(line.split()[1]) for line in (PROC / "stat").read_text().splitlines()
                    if line.startswith("btime "))
    except (OSError, StopIteration, ValueError, IndexError):
        return time.time()
    return boot + p.start / os.sysconf("SC_CLK_TCK")


def _downloads_only(p: Proc) -> bool:
    return any(a in ("-w", "--downloadonly") or (a.startswith("-S") and "w" in a) for a in p.cmdline.split("\0"))


_RUNNING = "] [PACMAN] Running "


def installer(p: Proc) -> bool:
    """Is this pacman, or what installs the system? A script shows as its interpreter with its path as an argument."""
    names = {os.path.basename(a) for a in p.cmdline.split("\0")[:3]}
    return p.comm == "pacman" or bool(names & INSTALLERS)


def in_units(table: dict[int, Proc], *units: str) -> set[int]:
    """The processes of these systemd units (services and scopes), by their cgroups."""
    names, out = set(units), set()
    for pid in table:
        try:
            path = (PROC / str(pid) / "cgroup").read_text()
        except OSError:
            continue
        if names & set(path.strip().split("/")):
            out.add(pid)
    return out


def has_install(pids, table: dict[int, Proc]) -> bool:
    """Is an install among these processes? (For what runs under one of them, give `descendants` too.)"""
    return any(installer(table[pid]) for pid in pids if pid in table)


def units_installing(*units: str) -> bool:
    """Is an install running in any of these units? Stopping one would end it halfway."""
    table = all_procs()
    return any(runs_install(table[pid]) for pid in in_units(table, *units) if pid in table)


def _program(p: Proc) -> str:
    """The name of what this process runs, past `sudo`, `env` and a shell that runs it."""
    argv = [a for a in p.cmdline.split("\0") if a]
    while argv and os.path.basename(argv[0]) in ("sudo", "env", *SHELLS):
        argv = argv[1:]
        while argv and argv[0].startswith("-"):
            argv = argv[1:]
    return os.path.basename(argv[0]) if argv else ""


def runs_install(p: Proc) -> bool:
    """Is this an install itself, and not a program that only names one (`man pacman`, `nano bombadil-install`)?"""
    return p.comm == "pacman" or _program(p) in INSTALLERS


def _runs_bombadil_install(p: Proc) -> bool:
    """Is this bombadil-install itself, and not a program that only names it (`less bombadil-install`)?"""
    return _program(p) == "bombadil-install"


def system_installers(table: dict[int, Proc]) -> list[Proc]:
    """The processes that are bombadil-install: the script, the sudo above it and the shells it starts of itself."""
    return [p for p in table.values() if _runs_bombadil_install(p)]


def in_install_session(pids, table: dict[int, Proc]) -> bool:
    """Is one of these inside bombadil-install's own tmux session? Closing its window leaves it running there, and
    `sudo bombadil-install` brings it back."""
    for pid in pids:
        seen = set()
        while pid in table and pid not in seen:
            seen.add(pid)
            argv = table[pid].cmdline.split("\0")
            if os.path.basename(argv[0]) == "tmux" and any(
                    argv[i:i + 2] == ["-L", INSTALL_SESSION] for i in range(len(argv))):
                return True
            pid = table[pid].ppid
    return False


def installer_is_writing(table: dict[int, Proc] | None = None) -> bool:
    """Is bombadil-install writing to the disk now? It holds sleep and shutdown off from just before its first write
    to the end of its clean-up (`stay_awake`), so asking who holds that is asking whether it can still be called off."""
    for p in (all_procs() if table is None else table).values():
        argv = p.cmdline.split("\0")
        if f"--why={INSTALL_REASON}" in argv and "systemd-inhibit" in {os.path.basename(a) for a in argv[:2]}:
            return True
    return False


def _runs_since(path: Path, since: float) -> list[str]:
    """pacman.log from a "Running" line written before `since` on, however long that is (all of it, when there is
    none): every run begun since then is in it."""
    with open(path, "rb") as f:
        position, tail = f.seek(0, os.SEEK_END), b""
        while position > 0:
            step = min(65536, position)
            position -= step
            f.seek(position)
            tail = f.read(step) + tail
            if any(_RUNNING in line and (_stamp(line) or since) < since
                   for line in tail.decode(errors="replace").splitlines()[1 if position else 0:]):
                break
    return tail.decode(errors="replace").splitlines()


def _stamp(line: str) -> float | None:
    try:
        return datetime.fromisoformat(line[1:line.index("]")]).timestamp()
    except ValueError:
        return None


def installing(pacmen: list[Proc], log: Path | None = None) -> bool:
    """Has pacman begun to change the system? Its own log says so: a hook or a transaction line since it wrote that it
    was running. A log that says nothing of this run (another log file, or a download only) is not taken for one."""
    pacmen = [p for p in pacmen if not _downloads_only(p)]
    if not pacmen:
        return False
    since = min(started_at(p) for p in pacmen) - 5
    try:
        lines = _runs_since(log or PACMAN_LOG, since)
    except OSError:
        return False
    runs = [i for i, line in enumerate(lines) if _RUNNING in line]
    if runs:
        # From the first run of these on: a second pacman that was refused the lock writes its own "Running" line
        # under the one that is installing. An earlier run's lines say nothing of these.
        recent = [i for i in runs if (_stamp(lines[i]) or 0) >= since]
        # Of those, the line that names a pacman that still runs: "since" has seconds to spare, and a short run
        # that has just finished would otherwise pass its transaction off as this one's.
        live = {"'" + " ".join(a for a in p.cmdline.split("\0") if a) + "'" for p in pacmen}
        first = next(iter([i for i in recent if lines[i].split(_RUNNING, 1)[1] in live] or recent), None)
        return first is not None and any("] [ALPM] " in line for line in lines[first + 1:])
    # No line says which run this is: a transaction written since this pacman started is taken for its own.
    return any("] [ALPM] " in line and (_stamp(line) or 0) >= since for line in lines)


def _reads_a_pipe(pid: int) -> bool:
    """Is this process reading a pipe other than its own input, as a shell does for "$(...)"? Holding it still could
    stall whoever writes there. What cannot be looked at counts as reading."""
    base = PROC / str(pid)
    try:
        for fd in os.listdir(base / "fd"):
            if int(fd) > 2 and os.readlink(base / "fd" / fd).startswith("pipe:"):
                flags = next(int(line.split()[1], 8) for line in (base / "fdinfo" / fd).read_text().splitlines()
                             if line.startswith("flags:"))
                if flags & os.O_ACCMODE == os.O_RDONLY:
                    return True
    except (OSError, ValueError, StopIteration):
        return True
    return False


def cgroup_of(pid: int) -> Path | None:
    """The cgroup v2 directory of a process, when it is an agent's scope of ours (`AGENT_SCOPES`)."""
    try:
        for line in (PROC / str(pid) / "cgroup").read_text().splitlines():
            if line.startswith("0::"):
                path = CGROUP_ROOT / line[3:].lstrip("/")
                return path if path.name.startswith(AGENT_SCOPES) else None
    except OSError:
        pass
    return None


def _left_from_remote_pane(pid: int) -> bool:
    """A program that detached from a pane on the remote control's tmux server: tmux gave the pane a scope of its own
    and the program no longer comes from that server, so neither tells. The TMUX it was started with does."""
    try:
        if "/tmux-spawn-" not in (PROC / str(pid) / "cgroup").read_text():
            return False
        env = (PROC / str(pid) / "environ").read_bytes()
    except OSError:
        return False
    return any(e.startswith(b"TMUX=") and e[5:].split(b",")[0].endswith(b"/" + REMOTE_TMUX.encode()) for e in env.split(b"\0"))


def under_remote_control(pid: int) -> bool:
    """Is this process, or one it comes from, a `claude remote-control` or what it started? An agent there is steered
    from another device, so what only the person does is refused to it. Its scope (`AGENT_SCOPES`) says the same
    for Bombadil's own; this also covers one somebody started themselves, one that was already running when
    Bombadil began to give it a scope, and what Bombadil's remote control tmux server starts later: tmux puts each
    pane in a scope of its own, but the server stays in ours."""
    if _left_from_remote_pane(pid):
        return True
    seen = set()
    while pid > 1 and pid not in seen:
        seen.add(pid)
        p = read(pid)
        if p is None:
            return False
        argv = p.cmdline.split("\0")
        if "remote-control" in argv[1:3] and any("claude" in os.path.basename(a) for a in argv[:2]):
            return True
        if (cg := cgroup_of(pid)) is not None and cg.name.startswith("bombadil-remote-"):
            return True
        pid = p.ppid
    return False


def in_turn_scope(pid: int) -> bool:
    """Is this process inside a scope of the agent's, or under a remote control? `cgroup_of` says "no" for a process
    whose cgroup it cannot read, which would let one that cannot be told pass for the person, so the file is read
    first: what cannot be read raises, and the caller refuses that as the agent's."""
    (PROC / str(pid) / "cgroup").read_text()
    return cgroup_of(pid) is not None or under_remote_control(pid)


def scope_cgroup(unit: str | None, runner=subprocess.run) -> Path | None:
    """The cgroup of a turn's scope by its unit name, for when its first process is gone."""
    if not unit or not scope_supported():
        return None
    try:
        r = runner(["systemctl", "--user", "show", "-P", "ControlGroup", f"{unit}.scope"],
                   capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    cg = (r.stdout or "").strip()
    path = CGROUP_ROOT / cg.lstrip("/") if cg else None
    return path if path is not None and path.name.startswith("bombadil-turn-") else None


def cgroup_pids(cg: Path) -> set[int]:
    try:
        return {int(x) for x in (cg / "cgroup.procs").read_text().split()}
    except (OSError, ValueError):
        return set()


_scope_ok: bool | None = None


# --expand-environment=no: systemd-run would otherwise expand $VARS in the command's arguments.
SCOPE = ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--expand-environment=no"]


def scope_supported() -> bool:
    """Can this session put a command in a transient systemd user scope? Checked once, with
    the same flags a turn uses, so an older systemd without one of them falls back cleanly."""
    global _scope_ok
    if _scope_ok is None:
        _scope_ok = False
        if os.environ.get("BOMBADIL_NO_SCOPE") != "1" and Path("/run/systemd/system").exists():
            try:
                r = subprocess.run([*SCOPE, "--", "true"], capture_output=True, timeout=5, check=False,
                                   stdin=subprocess.DEVNULL)
                _scope_ok = r.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                pass
    return _scope_ok


def in_scope(cmd: list[str], unit: str) -> list[str]:
    """`cmd`, run in its own scope when possible. systemd-run --scope execs the command in
    place, so the pid, stdin and stdout are the command's own."""
    if not scope_supported():
        return cmd
    return [*SCOPE, f"--unit={unit}", "--", *cmd]


def _protected(pid: int, procs: dict[int, Proc], memo: dict[int, bool]) -> bool:
    """Is this process a window the turn opened, or a child of one?"""
    seen = []
    p = procs.get(pid)
    result = False
    while p is not None:
        if p.pid in memo:
            result = memo[p.pid]
            break
        seen.append(p.pid)
        if _is_window(p.cmdline):
            result = True
            break
        p = procs.get(p.ppid)
    for s in seen:
        memo[s] = result
    return result


class Stopper:
    def __init__(self, sudo=("sudo", "-n"), grace: float = 3.0, runner=subprocess.run,
                 pacman_grace: float = 900.0, install_grace: float = 3600.0):
        self.sudo = list(sudo)
        self.grace = grace
        self.pacman_grace = pacman_grace   # how long a package may take to finish after Stop
        self.install_grace = install_grace   # and bombadil-install, which copies a system to a disk or a stick
        self._run = runner

    def members(self, root: int, cg: Path | None = None, pgid: int | None = None,
                roots=()) -> dict[int, Proc]:
        """Every live process of the turn rooted at `root`, minus the windows it opened: the
        root's descendants, everything in its scope's cgroup and process group, and the
        descendants of `roots` (earlier members, which may have been reparented since)."""
        procs = all_procs()
        pids = descendants(root, procs) | {root}
        for r in roots:
            pids |= descendants(r, procs) | {r}
        if cg is None:
            cg = cgroup_of(root)
        if cg is not None:
            pids |= cgroup_pids(cg)
        if pgid is not None and pgid > 1:
            pids |= {p.pid for p in procs.values() if p.pgrp == pgid}
        pids.discard(os.getpid())
        memo: dict[int, bool] = {}
        return {pid: procs[pid] for pid in pids if pid in procs and not _protected(pid, procs, memo)}

    def _signal(self, targets: dict[int, Proc], sig: int, relayed: bool = False) -> None:
        """Send `sig` to each target that is still the same process. With `relayed`, root
        commands whose sudo is a target too are left to sudo, which passes the signal on."""
        need_root = []
        for p in targets.values():
            now = read(p.pid)
            if now is None or now.start != p.start:
                continue  # gone, or the pid now belongs to someone else
            if relayed and p.uid == 0:
                parent = targets.get(p.ppid)
                if parent is not None and parent.comm == "sudo" and parent.uid != 0:
                    continue
            try:
                os.kill(p.pid, sig)
            except ProcessLookupError:
                pass
            except PermissionError:
                need_root.append(p.pid)
        if need_root:
            self._run([*self.sudo, "kill", f"-{signal.Signals(sig).name.removeprefix('SIG')}", "--",
                       *map(str, need_root)], capture_output=True, check=False, timeout=5)

    @staticmethod
    def _alive(targets: dict[int, Proc]) -> dict[int, Proc]:
        out = {}
        for pid, p in targets.items():
            now = read(pid)
            if now is not None and now.start == p.start and not _zombie(pid):
                out[pid] = p
        return out

    def _wait(self, targets: dict[int, Proc], seconds: float) -> dict[int, Proc]:
        deadline = time.monotonic() + seconds
        alive = self._alive(targets)
        while alive and time.monotonic() < deadline:
            time.sleep(0.1)
            alive = self._alive(alive)
        return alive

    @staticmethod
    def _pacman_tree(members: dict[int, Proc],
                     pacmen: dict[int, Proc] | None = None) -> tuple[dict[int, Proc], dict[int, Proc]]:
        """(pacman and the sudo above it, pacman's hooks and scriptlets) among the members."""
        if pacmen is None:
            pacmen = {pid: p for pid, p in members.items() if p.comm == "pacman"}
        if not pacmen:
            return {}, {}
        top = dict(pacmen)
        for p in pacmen.values():
            parent = members.get(p.ppid)
            while parent is not None and parent.comm == "sudo":
                top[parent.pid] = parent
                parent = members.get(parent.ppid)
        procs = all_procs()
        below = set()
        for pid in pacmen:
            below |= descendants(pid, procs)
        hooks = {pid: members.get(pid) or procs[pid] for pid in below if pid in procs and pid not in top}
        return top, hooks

    @staticmethod
    def _installers(members: dict[int, Proc]) -> dict[int, Proc]:
        """The pacmans among these that are changing the system now. (One that has ended and waits for a held shell
        to notice is not.)"""
        return {pid: p for pid, p in members.items() if p.comm == "pacman" and not _zombie(pid) and installing([p])}

    def _spared(self, members: dict[int, Proc]) -> set[int]:
        """An installing pacman or bombadil-install, what it started and the sudo above it: Stop never signals
        these."""
        top, hooks = self._pacman_tree(members, self._installers(members))
        return set(top) | set(hooks) | set(self._system_install(members))

    @staticmethod
    def _system_install(members: dict[int, Proc]) -> dict[int, Proc]:
        """The turn's own bombadil-install while it writes to the disk: its script, what it started and the sudo
        above it. Empty before it has written anything, when it stops like anything else."""
        own = {p.pid: p for p in system_installers(members) if not _zombie(p.pid)}
        if not own or not installer_is_writing():
            return {}
        table = all_procs()
        tree = dict(own)
        for p in own.values():
            for pid in descendants(p.pid, table):
                tree[pid] = members.get(pid) or table[pid]
            parent = members.get(p.ppid)
            while parent is not None and parent.comm == "sudo":
                tree[parent.pid] = parent
                parent = members.get(parent.ppid)
        return tree

    @staticmethod
    def _shells_above(members: dict[int, Proc], pacman: dict[int, Proc]) -> dict[int, Proc]:
        """The shells that wait for an installing pacman and would run the next command of their line when it ends.
        They are held still until it has, and then killed while still held."""
        out = {}
        for p in pacman.values():
            parent = members.get(p.ppid) if p.comm == "pacman" else None
            while parent is not None:
                if parent.comm in SHELLS and not _reads_a_pipe(parent.pid):
                    out[parent.pid] = parent
                parent = members.get(parent.ppid)
        return out

    def _finish_system_install(self, root: int, cg: Path | None, seen: dict[int, Proc], tree: dict[int, Proc],
                               notify) -> float:
        """Let the turn's bombadil-install run to its end, holding still the shells that would run the next command
        of their line. Nothing else is frozen or signalled: whoever reads its output must go on reading it, or the
        script ends on its next line. Returns how long it waited."""
        held = {}
        for p in tree.values():
            parent = seen.get(p.ppid)
            while parent is not None:
                if parent.pid not in tree and parent.comm in SHELLS and not _reads_a_pipe(parent.pid):
                    held[parent.pid] = parent
                parent = seen.get(parent.ppid)
        self._signal(held, signal.SIGSTOP)
        t0 = time.monotonic()
        try:
            if notify is not None:
                notify("Finishing the install first")
            while busy := self._system_install(self.members(root, cg, root, roots=seen)):
                left = t0 + self.install_grace - time.monotonic()
                if left <= 0:
                    break
                self._wait(busy, min(left, 1.0))
        finally:
            # Killed, not interrupted: bash ignores a SIGINT once the command it waited for has ended well.
            self._signal(held, signal.SIGKILL)
        return time.monotonic() - t0

    def _wait_install(self, root: int, cg: Path | None, seen: dict[int, Proc], seconds: float) -> dict[int, Proc]:
        """Wait until no pacman of the turn is changing the system, the next one of a chain of them too. Returns the
        ones still at it after `seconds`."""
        deadline = time.monotonic() + seconds
        while busy := self._installers(self.members(root, cg, root, roots=seen)):
            left = deadline - time.monotonic()
            if left <= 0:
                return busy
            self._wait(busy, min(left, 1.0))
        return {}

    def stop(self, root: int, unit: str | None = None, notify=None) -> dict:
        """End the turn rooted at `root` (its scope is `unit`, when it has one). `notify(text)`
        is told when Stop has to wait for something. Returns what it did, for the log."""
        # Found once, while the root may still be alive: after it exits, its scope and
        # process group are the only ways to reach what it left running.
        cg = cgroup_of(root) or scope_cgroup(unit, self._run)
        first = self.members(root, cg, root)
        out = {"interrupted": 0, "terminated": 0, "killed": 0, "waited": 0.0}
        if tree := self._system_install(first):
            out["waited"] = round(self._finish_system_install(root, cg, first, tree, notify), 1)
            first = self.members(root, cg, root, roots=first)
            # Still writing after all that time: it is left as it is, and nothing below is done to it (its own
            # pacman, in the new system, writes a log that says nothing to `installing`).
            left_alone = self._system_install(first)
            first = {pid: p for pid, p in first.items() if pid not in left_alone}
        pacman, hooks = self._pacman_tree(first)
        busy = {}   # pacman still running after its long grace: left alone for good
        interrupted: set[int] = set()
        if pacman and installing([p for p in pacman.values() if p.comm == "pacman"]):
            # Not interrupted, and no reader is frozen: that would stall pacman's output.
            held = self._shells_above(first, pacman)
            self._signal(held, signal.SIGSTOP)
            try:
                if notify is not None:
                    notify("Finishing the install first")
                t0 = time.monotonic()
                busy = self._wait_install(root, cg, first, self.pacman_grace)
                out["waited"] = round(out["waited"] + time.monotonic() - t0, 1)
            finally:
                # Killed, not interrupted: bash ignores a SIGINT once the command it waited for has ended well,
                # and would go on to the next one of its line.
                self._signal(held, signal.SIGKILL)
        elif pacman:
            frozen = {pid: p for pid, p in first.items() if pid not in pacman and pid not in hooks}
            self._signal(frozen, signal.SIGSTOP)
            try:
                if notify is not None:
                    notify("Stopping after this package")
                t0 = time.monotonic()
                self._signal(pacman, signal.SIGINT, relayed=True)
                busy = self._wait({pid: p for pid, p in pacman.items() if p.comm == "pacman"}, self.pacman_grace)
                out["waited"] = round(out["waited"] + time.monotonic() - t0, 1)
            finally:
                # The rest gets its SIGINT before it runs again.
                self._signal(frozen, signal.SIGINT, relayed=True)
                self._signal(frozen, signal.SIGCONT)
                interrupted = set(frozen)
        spare = set(busy)
        if busy:
            spare |= set(pacman) | set(hooks)
        found = self.members(root, cg, root, roots=first)
        spare |= self._spared(found)      # one that began meanwhile
        targets = {pid: p for pid, p in found.items() if pid not in spare}
        # 1. SIGINT: the CLI saves its conversation, sudo relays it.
        self._signal({pid: p for pid, p in targets.items() if pid not in interrupted}, signal.SIGINT, relayed=True)
        left = self._wait(targets, self.grace)
        # Anything that started meanwhile belongs to the turn too, even if its parent is gone.
        now = self.members(root, cg, root, roots=list(first) + list(targets))
        spare |= self._spared(now)
        left.update({pid: p for pid, p in now.items() if pid not in targets})
        left = {pid: p for pid, p in left.items() if pid not in spare}
        # 2. SIGTERM, then 3. SIGKILL for whatever is still there.
        killed = {}
        if left:
            self._signal(left, signal.SIGTERM)
            killed = self._wait(left, 1.0)
            if killed:
                self._signal(killed, signal.SIGKILL)
        if pacman or any(p.comm == "pacman" for p in left.values()):
            self._unlock_pacman()
        out.update(interrupted=len(targets) + len(pacman), terminated=len(left), killed=len(killed))
        return out

    def _unlock_pacman(self) -> None:
        # Only a lock nobody holds: pacman may still be finishing on its own.
        for _ in range(20):
            if not any(p.comm == "pacman" for p in all_procs().values()):
                break
            time.sleep(0.25)
        else:
            return
        if PACMAN_LOCK.exists():
            self._run([*self.sudo, "rm", "-f", str(PACMAN_LOCK)], capture_output=True, check=False, timeout=5)


def _is_window(cmdline: str) -> bool:
    """cmdline is NUL-joined argv as read from /proc (see `read`)."""
    argv = cmdline.split("\0")
    if any(a in PROTECTED_ARGS for a in argv):
        return True
    names = [os.path.basename(a) for a in argv[:2]]
    if names and names[0] in ("nautilus",):
        return True
    # bombadil-app run <name>, started directly or as `python3 .../bombadil-app run <name>`
    return any(n == "bombadil-app" and argv[i + 1:i + 2] == ["run"] for i, n in enumerate(names))


def _zombie(pid: int) -> bool:
    try:
        stat = (PROC / str(pid) / "stat").read_text()
        return stat[stat.rindex(")") + 2] == "Z"
    except (OSError, ValueError, IndexError):
        return True
