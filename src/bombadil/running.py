"""What runs on this computer, and closing it: the windows, and the programs that have no window.

Read from Hyprland, /proc and systemd, never from the model. It serves the "running" card, the words "close terminal",
"close terminals" and "close window", and the x on a window (docs/architecture/running.md).

Two rules shape it. Nothing is ended without the person asking for it by name or by press, and a window with work in it
asks once more, since closing has no undo. And only what can be named with certainty is listed: the desktop itself
(Hyprland, the bar, agentd, sound, portals) is never a row and never has a button.
"""

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import hypr, procs, remote
from . import jobs as jobs_mod
from .appkit import placement
from .mail import engine

CARD_ID = "running"
SOURCE = "running"
# What each kind of thing with no window is called in the history ("stopped a service").
KINDS = {"session": "coding session", "job": "background job", "remote": "remote control", "app": "app",
         "unit": "service", "leftover": "program an ask had left running"}
MAX_ROWS = 40                     # the list scrolls; more than this is said in one row
# How long a close is watched. A window that is going is gone in well under a second, a slow or busy machine takes
# longer, and saying "has not closed" of a window that then goes is worse than a line that comes late.
CLOSE_WAIT = 6.0
# Said when Hyprland does not answer: nothing is known about the windows, so nothing is said to be gone or closed.
_BLIND = "I cannot ask Hyprland about the windows just now"

# The window classes of a terminal. A coding session's viewer and the details drawer are foot too, with classes of
# their own, and are not terminals a person typed into.
TERMINALS = frozenset({"foot", "footclient", "bombadil-terminal", "kitty", "Alacritty", "alacritty"})
_SHELL_ARGS = frozenset({"-l", "-i", "--login", "--interactive"})   # what an interactive shell is started with
_SESSION = "bombadil-session-"
_APP = "bombadil-app-"
_CALL = re.compile(r"^chrome-.*-Default$")
_ADDRESS = re.compile(r"^0x[0-9a-fA-F]+$")
_PLAIN_ARG = re.compile(r"^[\w./:@-]{1,32}$")
_SECRETISH = re.compile(r"token|key|pass|secret|auth|cred", re.IGNORECASE)
# What holds other people's work inside it: a terminal multiplexer, or a shell somebody types into. Never a row.
_MULTIPLEXERS = ("tmux", "zellij", "screen", "SCREEN")
# Helpers that a program starts for itself; stopping them only breaks what still uses them.
_HELPERS = frozenset({"gpg-agent", "ssh-agent", "dbus-daemon", "dbus-launch", "gvfsd", "keyboxd"})

# Parts of the desktop that start as user services. A service of these names is never a row.
_DESKTOP_UNITS = ("bombadil-", "pipewire", "wireplumber", "xdg-", "dbus", "dconf", "gvfs", "at-spi", "gpg-agent",
                  "ssh-agent", "systemd-", "p11-kit", "gnome-keyring", "evolution-", "tracker-", "localsearch",
                  "polkit", "mako", "swayidle", "hypridle", "hyprpolkit")
_APP_UNIT_DESKTOP = ("app-org.freedesktop.", "app-org.gnome.evolution", "app-org.a11y.", "app-at-spi", "app-gnome-",
                     "app-org.gnome.SettingsDaemon", "app-geoclue", "app-xdg-", "app-im-launch", "app-org.kde.")

TERMINAL_WORK = 22               # how much of a program's name a button says


@dataclass
class Window:
    address: str
    pid: int
    cls: str
    title: str
    kind: str                    # terminal | session | app | browser | files | details | call | other
    name: str = ""               # "Terminal 2", "reviewer on Bombadil", "Files"
    app: str = ""                # a kit app's name
    state: str = ""              # terminals: idle | busy | unknown; any window: installing
    what: str = ""               # the program inside a busy terminal
    folder: str = ""             # where an idle shell stands, "~/x"
    shown: bool = False          # on the screen now
    focus: int = 1000            # focusHistoryID: 0 is the window in front
    order: int = 0               # when it was opened, as far as Hyprland says
    number: int = 0

    @property
    def terminal(self) -> bool:
        return self.kind == "terminal"

    @property
    def plain(self) -> str:
        """What the line, the history and the next turn call it. A title is written by whoever made the page or the
        document, so it stays on the card and goes nowhere else."""
        if self.terminal:
            return self.name
        if self.kind == "session":
            return f"the window of {self.name}"
        if self.kind == "app":
            return self.app.replace("-", " ").capitalize()
        return {"files": "Files", "browser": "the browser", "details": "the details drawer",
                "call": "the call"}.get(self.kind, "the window")


@dataclass
class Item:
    """A program that runs with no window of its own."""

    key: str                     # the row's id
    kind: str                    # session | job | remote | leftover | unit | app
    title: str
    sub: str
    stoppable: bool = True
    ref: object = None
    ask: str = "Stop it?"        # what its button says before the second press
    warn: str = ""               # what else a stop would end, said with that question


@dataclass
class Outcome:
    ok: bool
    text: str
    confirm: str = ""            # what a second press would say to do it anyway: "Close htop?"


def _sq(text: str) -> str:
    return " ".join(str(text).split())


def label(p: procs.Proc) -> str:
    """What a process is called, in a few words: "htop", "bombadil remote show", "python3 -m http.server". Arguments
    that could hold a secret are left out."""
    argv = [a for a in p.cmdline.split("\0") if a]
    if not argv:
        return p.comm
    name = os.path.basename(argv[0]).lstrip("-") or p.comm
    rest = argv[1:]
    if re.match(r"^(python[\d.]*|node|bun|perl|ruby)$", name) and rest:
        if rest[0] == "-m" and len(rest) > 1:
            name, rest = f"{name} -m {os.path.basename(rest[1])}", rest[2:]
        elif not rest[0].startswith("-"):
            name, rest = os.path.basename(rest[0]), rest[1:]
    words = [name]
    for a in rest:
        if a.startswith("-") or not _PLAIN_ARG.match(a) or _SECRETISH.search(a):
            continue
        words.append(a)
        if len(words) == 3:
            break
    return _sq(" ".join(words))


def _interactive_shell(p: procs.Proc) -> bool:
    if p.comm not in procs.SHELLS:
        return False
    return all(a in _SHELL_ARGS for a in p.cmdline.split("\0")[1:] if a)


def installing(window_pid: int, table: dict[int, procs.Proc]) -> bool:
    """Is an install running in this window?"""
    return procs.has_install(procs.descendants(window_pid, table) | {window_pid}, table)


def inside(window_pid: int, cls: str, table: dict[int, procs.Proc]) -> tuple[str, str, int]:
    """What a terminal window runs: its state, the program in it, and its shell. `idle` only for one shell with nothing
    under it; anything that cannot be told is "unknown", which is treated as work (closing has no undo)."""
    if cls == "footclient":
        return "unknown", "", 0          # one foot server holds every footclient window, so its pid says nothing
    kids = sorted((p for p in table.values() if p.ppid == window_pid), key=lambda p: p.start)
    if not kids:
        return "unknown", "", 0
    if len(kids) > 1:
        return "busy", label(kids[-1]), 0
    shell = kids[0]
    if not _interactive_shell(shell):
        return "busy", label(shell), 0
    inner = sorted((p for p in table.values() if p.ppid == shell.pid), key=lambda p: p.start)
    if not inner:
        return "idle", "", shell.pid
    return "busy", label(inner[-1]), shell.pid


def _short_folder(pid: int, home: Path) -> str:
    try:
        cwd = Path(os.readlink(procs.PROC / str(pid) / "cwd"))
    except OSError:
        return ""
    if cwd == home:
        return ""
    try:
        return "~/" + str(cwd.relative_to(home))
    except ValueError:
        return str(cwd)


def kind_of(client: dict) -> str | None:
    """What sort of window this entry of `j/clients` is, or None for one that is not the person's to close (the mail
    engine draws nothing they use)."""
    if engine.is_engine_window(client):
        return None
    cls = str(client.get("class") or client.get("initialClass") or "")
    if cls.startswith(_SESSION):
        return "session"
    if cls.startswith(_APP):
        return "app"
    if cls == "bombadil-details":
        return "details"
    if cls == "bombadil-browser":
        return "browser"
    if cls == "org.gnome.Nautilus":
        return "files"
    if _CALL.match(cls):
        return "call"
    if cls in TERMINALS:
        return "terminal"
    return "other"


class Running:
    """The windows and the programs, and closing them. Blocking: agentd calls it in a thread."""

    def __init__(self, hyprland: hypr.Hyprland | None = None, *, dev=None, jobs=None,
                 turn_unit: Callable[[], str | list[str] | None] | None = None, home: Path | None = None,
                 runner=subprocess.run, clock=time.time, sleep=time.sleep, kill=os.kill,
                 apps_running=placement.running, close_app=placement.close):
        self.hypr = hyprland or hypr.Hyprland()
        self.dev = dev
        self.jobs = jobs
        self.turn_unit = turn_unit or (lambda: None)
        self.home = home or Path.home()
        self._run = runner
        self._clock, self._sleep, self._kill = clock, sleep, kill
        self._apps_running, self._close_app = apps_running, close_app
        self._numbers: dict[str, int] = {}       # a terminal's number stays with its window
        self._rows: dict[str, Window | Item] = {}
        self.counts = (0, 0)
        self._blind = False                      # Hyprland could not be asked the last time

    # -- what there is --

    def _monitors(self) -> list[dict]:
        return json.loads(self.hypr.request("j/monitors"))

    def windows(self) -> list[Window]:
        """Every window a person has, terminals first and in the order of their numbers. Empty without Hyprland."""
        try:
            clients = self.hypr.clients()
            monitors = self._monitors()
        except (OSError, RuntimeError, ValueError):
            self._blind = True
            return []
        self._blind = False
        table = procs.all_procs()
        up: set = set()
        for m in monitors:
            up.add((m.get("activeWorkspace") or {}).get("name"))
            special = (m.get("specialWorkspace") or {}).get("name")
            if special:
                up.add(special)
        out: list[Window] = []
        for c in clients:
            kind = kind_of(c)
            address = str(c.get("address") or "")
            if kind is None or not _ADDRESS.match(address) or c.get("mapped") is False:
                continue
            cls = str(c.get("class") or c.get("initialClass") or "")
            try:
                order = int(str(c.get("stableId") or "0"), 16)
            except ValueError:
                order = 0
            w = Window(address, int(c.get("pid") or 0), cls, _sq(c.get("title") or ""), kind,
                       shown=(c.get("workspace") or {}).get("name") in up and not c.get("hidden"),
                       focus=int(c.get("focusHistoryID", 1000)), order=order or int(c.get("pid") or 0))
            if installing(w.pid, table):            # (a footclient's is the foot server: any of its windows holds all)
                w.state, w.what = "installing", "an install"
            elif kind == "terminal":
                w.state, w.what, shell = inside(w.pid, cls, table)
                if w.state == "idle":
                    w.folder = _short_folder(shell, self.home)
            out.append(w)
        self._name(out)
        return sorted(out, key=lambda w: (not w.terminal, w.number if w.terminal else 0, w.name.lower(), w.order))

    def _name(self, windows: list[Window]):
        terminals = sorted((w for w in windows if w.terminal), key=lambda w: (w.order, w.address))
        live = {w.address for w in terminals}
        self._numbers = {a: n for a, n in self._numbers.items() if a in live}
        for w in terminals:
            if w.address not in self._numbers:
                n = 1
                while n in self._numbers.values():
                    n += 1
                self._numbers[w.address] = n
            w.number = self._numbers[w.address]
        sessions = {s.app_id: s.title for s in self.dev.sessions.values()} if self.dev is not None else {}
        for w in windows:
            if w.terminal:
                w.name = f"Terminal {w.number}"
            elif w.kind == "session":
                w.name = sessions.get(w.cls, "Coding session")
            elif w.kind == "app":
                w.app = w.cls[len(_APP):]
                w.name = w.title or w.app.replace("-", " ").capitalize()
            elif w.kind == "files":
                w.name = "Files"
            elif w.kind == "browser":
                w.name = "Browser"
            elif w.kind == "details":
                w.name = "Details"
            elif w.kind == "call":
                w.name = w.title or "Call"
            else:
                w.name = w.title or w.cls or "A window"

    @staticmethod
    def front(windows: list[Window]) -> Window | None:
        """The window in front: the one you last used of those on the screen. A window in a hidden drawer is not."""
        shown = [w for w in windows if w.shown]
        return min(shown, key=lambda w: w.focus) if shown else None

    def items(self, windows: list[Window]) -> list[Item]:
        """The programs with no window. Each source is one that knows for sure what it lists."""
        return [*self._sessions(), *self._jobs(), *self._remote(), *self._apps(windows), *self._units(windows),
                *self._leftovers(windows)]

    def _sessions(self) -> list[Item]:
        if self.dev is None:
            return []
        out = []
        for s in list(self.dev.sessions.values()):
            if not s.alive:
                continue
            state = {"working": "working", "asked": "waiting for you", "done": "finished", "failed": "failed",
                     "idle": "idle", "asleep": "asleep"}.get(s.state, s.state)
            if getattr(s, "remote", False):
                sub = f"remote control, {state}" + (f" · “{s.about}”" if s.about else "")
                out.append(Item(f"s:{_digest(s.key)}", "session", s.title, sub, stoppable=False, ref=s.key))
            elif s.yours:
                out.append(Item(f"s:{_digest(s.key)}", "session", s.title, f"{state}, in a terminal of yours",
                                stoppable=False, ref=s.key))
            else:
                out.append(Item(f"s:{_digest(s.key)}", "session", s.title, f"coding session, {state}", ref=s.key))
        return out

    def _jobs(self) -> list[Item]:
        if self.jobs is None:
            return []
        now = self._clock()
        out = []
        for j in self.jobs.snapshot()["jobs"]:
            if j["state"] != "running":
                continue
            if j["kind"] == "timer" and j.get("deadline"):
                sub = f"timer, {jobs_mod.span(max(0, j['deadline'] - now))} left"
            else:
                sub = f"background job, running {jobs_mod.span(max(0, now - j['started']))}"
            out.append(Item(f"j:{j['id']}", "job", _sq(j["title"]), sub, ref=j["id"]))
        return out

    def _remote(self) -> list[Item]:
        if shutil.which("tmux") is None:
            return []
        try:
            on = remote.read_state(self._run).running
        except (OSError, subprocess.SubprocessError):
            return []
        if not on:
            return []
        n = len(self._remote_sessions())
        item = Item("remote", "remote", "Remote control", "claude.ai/code and the Claude app can reach this computer")
        if n:   # said before the press: everything it serves ends with it
            s = "s" if n > 1 else ""
            item.sub = f"stopping it also ends {n} remote session{s}"
            item.ask = f"End {n} session{s}?"
            item.warn = f"{n} remote session{s} end{'' if n > 1 else 's'} with it."
        return [item]

    def _remote_sessions(self) -> list:
        """The live coding sessions that Bombadil's remote control serves (dev.py): stopping it ends them."""
        if self.dev is None:
            return []
        served = [s for s in list(self.dev.sessions.values()) if s.alive and getattr(s, "remote", False)]
        return remote.own(served, self._run)

    def _apps(self, windows: list[Window]) -> list[Item]:
        if self._blind:
            return []      # an app whose window cannot be seen would look like one with none
        seen = {w.app for w in windows if w.kind == "app"}
        return [Item(f"a:{name}", "app", name.replace("-", " ").capitalize(), "an app with no window", ref=name)
                for name in sorted(self._apps_running()) if name not in seen]

    def _units(self, windows: list[Window]) -> list[Item]:
        """User services that are the person's own: started as an app (app-*.service) or written under
        ~/.config/systemd/user. Services of the desktop are left out, and so is one that has a window, or work
        somebody may be in (a tmux server started as a service)."""
        if self._blind:
            return []
        try:
            listed = self._run(["systemctl", "--user", "list-units", "--type=service", "--state=running",
                                "--no-legend", "--plain", "--full"], capture_output=True, text=True, timeout=5,
                               check=False)
        except (OSError, subprocess.SubprocessError):
            return []
        names = [line.split()[0] for line in (listed.stdout or "").splitlines() if line.strip()]
        names = [n for n in names if n.endswith(".service") and not n.startswith(_DESKTOP_UNITS)
                 and not n.startswith(_APP_UNIT_DESKTOP) and not n.startswith("-")]
        if not names:
            return []
        try:
            shown = self._run(["systemctl", "--user", "show", "-p", "Id", "-p", "FragmentPath", "-p", "Description",
                               "-p", "MainPID", "--", *names], capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            return []
        table = procs.all_procs()
        around = _around_windows(windows, table)
        own = str(self.home / ".config" / "systemd" / "user") + "/"
        out = []
        for block in (shown.stdout or "").split("\n\n"):
            props = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
            unit = props.get("Id", "")
            if not unit or not (unit.startswith("app-") or props.get("FragmentPath", "").startswith(own)):
                continue
            main = props.get("MainPID", "0")
            mine = procs.in_units(table, unit)
            if main.isdigit() and int(main):
                mine |= {int(main)} | procs.descendants(int(main), table)
            if mine & around or any(_is_work(table[p]) for p in mine if p in table):
                continue
            out.append(Item(f"u:{_digest(unit)}", "unit", unit_title(unit),
                            _sq(props.get("Description") or "a service of yours")[:80], ref=unit))
        return out

    def _leftovers(self, windows: list[Window]) -> list[Item]:
        """Programs an earlier ask left running: processes still in the systemd scope of a turn that is over."""
        if self._blind:
            return []      # without the windows, their processes would look like programs with none
        table = procs.all_procs()
        current = self.turn_unit()     # one unit, or one for each turn that runs
        ours = {f"{unit}.scope" for unit in ([current] if isinstance(current, str) else current or ())}
        spared = {os.getpid()} | _around_windows(windows, table) | _around_installs(table)
        found: dict[int, str] = {}
        for pid, p in table.items():
            if pid in spared or _protected(p):
                continue
            cg = procs.cgroup_of(pid)
            if cg is None or not cg.name.startswith("bombadil-turn-"):
                continue
            if cg.name in ours:
                continue
            found[pid] = cg.name
        out = []
        for pid in sorted(found):
            p = table[pid]
            if p.ppid in found and found[p.ppid] == found[pid]:
                continue
            if _holds_work(pid, table):
                continue
            out.append(Item(f"p:{pid}:{p.start}", "leftover", label(p), "left running by an earlier ask",
                            ref=(pid, p.start, found[pid])))
        return out

    # -- closing --

    def _find(self, address: str) -> Window | None:
        return next((w for w in self.windows() if w.address == address), None)

    def _gone(self, address: str) -> bool:
        deadline = time.monotonic() + CLOSE_WAIT
        while True:
            try:
                if not any(c.get("address") == address for c in self.hypr.clients()):
                    return True
            except (OSError, RuntimeError, ValueError):
                return False
            if time.monotonic() >= deadline:
                return False
            self._sleep(0.1)

    def _unseen(self) -> Outcome | None:
        """When the windows could not be read just now: a list with nothing in it says nothing about what is open."""
        return Outcome(False, f"{_BLIND}, so nothing was done.") if self._blind else None

    def _question(self, w: Window) -> str:
        """What a first press asks before this window goes, or "" when nothing is lost by closing it."""
        if w.state == "busy":
            what = w.what if len(w.what) <= TERMINAL_WORK else w.what.split()[0][:TERMINAL_WORK]
            return f"Close {what}?" if what else "Close anyway?"
        if w.state == "unknown":
            return "Close anyway?"
        if w.kind == "browser":
            return "Close tabs?"
        if w.kind == "call":
            return "Leave call?"
        return ""

    def _close(self, w: Window) -> Outcome:
        # The selector is a table: a bare string is ignored by Hyprland, which would close the focused window instead.
        try:
            self.hypr.dispatch(f'hl.dsp.window.close({{ window = "address:{w.address}" }})')
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            return Outcome(False, f"Could not close {w.plain}: {_sq(e)[:120]}")
        if not self._gone(w.address):
            return Outcome(False, f"{_first_up(w.plain)} has not closed yet. It may be asking you something.")
        if w.kind == "session":
            return Outcome(True, f"Closed {w.plain}. The session goes on.")
        if w.state == "busy" and w.what:
            return Outcome(True, f"Closed {w.plain}, and {w.what} with it.")
        return Outcome(True, f"Closed {w.plain}.")

    def close_window(self, address: str, saw: str = "", force: bool = False) -> Outcome:
        """The x on a window, or Close on its row. A window with work in it is closed only by a second press: `saw`
        is what that press's button said, so work that changed since (htop became vim) asks again. `force`: the person
        named the window, so there is nothing to ask."""
        w = self._find(address)
        if w is None:
            return self._unseen() or Outcome(True, "That window is already gone.")
        if w.state == "installing":
            return Outcome(False, f"{_first_up(w.plain)} is installing. Closing it would stop that halfway, so it "
                                  "stays open until it is done.")
        question = self._question(w)
        if question and not force and saw != question:
            running = f"{w.name} runs {w.what}." if w.what else f"{_first_up(w.plain)} may have work in it."
            if w.kind == "browser":
                running = "Closing the browser closes its tabs."
            elif w.kind == "call":
                running = "Closing the window leaves the call."
            return Outcome(False, f"{running} Press again to close it.", confirm=question)
        return self._close(w)

    def close_terminals(self) -> Outcome:
        """"close terminals": every idle one. One with work in it is named and left open."""
        terminals = [w for w in self.windows() if w.terminal]
        if not terminals:
            return self._unseen() or Outcome(True, "No terminals are open.")
        closed, kept = 0, []
        for w in terminals:
            if w.state == "idle" and self._close(w).ok:
                closed += 1
            else:
                kept.append(w)
        parts = [f"Closed {closed} terminal{'s' if closed != 1 else ''}."] if closed else []
        for w in kept[:3]:
            why = f"runs {w.what}" if w.what else ("could not be closed" if w.state == "idle"
                                                    else "may have work in it")
            parts.append(f"{w.name} {why}, so it is still open.")
        if len(kept) > 3:
            parts.append(f"{len(kept) - 3} more are still open.")
        return Outcome(bool(closed) or not kept, " ".join(parts))

    def close_terminal(self, number: int | None = None) -> Outcome:
        """"close terminal" (the one in front, or the only one) and "close terminal 2"."""
        windows = self.windows()
        terminals = [w for w in windows if w.terminal]
        if not terminals:
            return self._unseen() or Outcome(True, "No terminals are open.")
        if number is not None:
            w = next((w for w in terminals if w.number == number), None)
            if w is None:
                return Outcome(False, f"There is no Terminal {number}.")
            return self.close_window(w.address, force=True)         # named by its number: the person means it
        front = self.front(terminals) or (terminals[0] if len(terminals) == 1 else None)
        if front is None:
            names = ", ".join(f"{w.name}" + (f" ({w.what})" if w.what else "") for w in terminals[:5])
            return Outcome(False, f"Which one? {names}. Say close terminal and its number, or close terminals "
                                  "for the idle ones.")
        if self._question(front) or front.state == "installing":
            what = f"runs {front.what}" if front.what else "may have work in it"
            return Outcome(False, f"{front.name} {what}. Say close terminal {front.number} to close it anyway.")
        return self._close(front)

    def close_front(self) -> Outcome:
        """"close window": the one you are looking at."""
        front = self.front(self.windows())
        if front is None:
            return self._unseen() or Outcome(False, "No window is in front.")
        if front.state == "installing":
            return self.close_window(front.address)          # which says why not
        if self._question(front):
            if front.terminal:
                what = f"runs {front.what}" if front.what else "may have work in it"
                return Outcome(False, f"{front.name} {what}. Say close terminal {front.number} to close it anyway.")
            return Outcome(False, f"{_first_up(front.plain)} asks before it closes: say running and press its Close.")
        return self._close(front)

    def show(self, address: str) -> Outcome:
        """Bring a window to the front (a drawer's window slides in)."""
        w = self._find(address)
        if w is None:
            return self._unseen() or Outcome(False, "That window is gone.")
        try:
            self.hypr.dispatch(f'hl.dsp.focus({{ window = "address:{w.address}" }})')
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            return Outcome(False, f"Could not show {w.plain}: {_sq(e)[:120]}")
        return Outcome(True, f"{_first_up(w.plain)} is in front.")

    # -- stopping what has no window --

    def stop(self, item: Item) -> Outcome:
        try:
            table = procs.all_procs()
            if procs.has_install(self._under(item, table), table):
                return _part_of_an_install(item)
            return getattr(self, f"_stop_{item.kind}")(item)
        except jobs_mod.JobError as e:
            return Outcome(False, str(e))
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            return Outcome(False, f"Could not stop {item.title}: {_sq(e)[:120]}")

    def _under(self, item: Item, table: dict[int, procs.Proc]) -> set[int]:
        """The processes that stopping this row would end. A job, a timer, a coding session and a service end with
        their whole cgroup; an app and remote control with what they started. (A leftover looks for itself.)"""
        if item.kind == "job":
            return procs.in_units(table, *(f"{jobs_mod._unit(kind, item.ref)}.service" for kind in ("job", "timer")))
        if item.kind == "session":
            session = self.dev.sessions.get(item.ref) if self.dev is not None else None
            return procs.in_units(table, f"{session.unit}.scope") if session is not None and session.unit else set()
        if item.kind == "unit":
            return procs.in_units(table, item.ref)
        if item.kind == "app":
            return _with_children(self._apps_running().get(item.ref, []), table)
        if item.kind == "remote":
            return remote.processes(self._run)
        return set()

    def _stop_session(self, item: Item) -> Outcome:
        session = self.dev.sessions.get(item.ref) if self.dev is not None else None
        if session is None or not session.alive:
            return Outcome(True, f"{item.title} had already ended.")
        ok, text = self.dev.end(session)
        return Outcome(ok, text)

    def _stop_job(self, item: Item) -> Outcome:
        if self.jobs is None or self.jobs.stop(item.ref) is None:
            return Outcome(True, f"{item.title} had already ended.")
        return Outcome(True, f"Stopped {item.title}.")

    def _stop_remote(self, item: Item) -> Outcome:
        ok, text = remote.stop(self._run, ended=len(self._remote_sessions()))
        return Outcome(ok, text)

    def _stop_app(self, item: Item) -> Outcome:
        return Outcome(True, _sq(self._close_app(item.ref)).capitalize() + ".")

    def _stop_unit(self, item: Item) -> Outcome:
        # Looked at again: what runs in it may have changed since the card was drawn.
        table = procs.all_procs()
        mine = procs.in_units(table, item.ref)
        windows = self.windows()
        if self._blind or mine & _around_windows(windows, table) or any(_is_work(table[p]) for p in mine):
            return _has_work_now(item)
        r = self._run(["systemctl", "--user", "stop", "--", item.ref], capture_output=True, text=True, timeout=30,
                      check=False)
        if r.returncode != 0:
            return Outcome(False, f"Could not stop {item.title}: {_sq(r.stderr)[:120]}")
        return Outcome(True, f"Stopped {item.title}. It starts again at the next sign-in if it is set to.")

    def _stop_leftover(self, item: Item) -> Outcome:
        pid, start, scope = item.ref
        table = procs.all_procs()
        head = table.get(pid)
        if head is None or head.start != start:
            return Outcome(True, f"{item.title} had already ended.")
        tree = [pid, *sorted(procs.descendants(pid, table))]
        tree = [p for p in tree if (cg := procs.cgroup_of(p)) is not None and cg.name == scope]
        if not tree:
            return Outcome(True, f"{item.title} had already ended.")
        if set(tree) & _around_installs(table):
            return _part_of_an_install(item)
        windows = self.windows()
        if self._blind or set(tree) & _around_windows(windows, table) or _holds_work(pid, table):
            return _has_work_now(item)
        self._signal(tree, signal.SIGTERM)
        if left := self._still_there(tree, table, 3.0):
            self._signal(left, signal.SIGKILL)       # only those still there: a freed pid may be another's by now
            if self._still_there(left, table, 2.0):
                return Outcome(False, f"Could not stop {item.title}.")
        return Outcome(True, f"Stopped {item.title}.")

    def _signal(self, pids: list[int], how: int):
        for p in pids:
            try:
                self._kill(p, how)
            except ProcessLookupError:
                pass
            except PermissionError:
                # Owned by root: the agent's own sudo started it, and the user has passwordless sudo.
                self._run(["sudo", "-n", "kill", f"-{int(how)}", str(p)], capture_output=True, check=False,
                          timeout=5)

    def _still_there(self, pids: list[int], was: dict[int, procs.Proc], wait: float) -> list[int]:
        """Which of these are still running after `wait` seconds (as soon as none is)."""
        deadline = time.monotonic() + wait
        while True:
            left = [p for p in pids if (now := procs.read(p)) is not None and now.start == was[p].start
                    and not _zombie(p)]
            if not left or time.monotonic() >= deadline:
                return left
            self._sleep(0.1)

    # -- the card --

    def card(self, armed: str = "") -> dict:
        """The "running" card: the windows, then what runs with none. `armed` is the row that waits for its second
        press, and its button says so."""
        windows = self.windows()
        items = self.items(windows)
        self._rows = {f"w:{w.address}": w for w in windows} | {i.key: i for i in items}
        self.counts = (len(windows), len(items))
        rows = [self._window_row(w, armed) for w in windows]
        idle = [w for w in windows if w.terminal and w.state == "idle"]
        if len(idle) >= 2:
            rows.append({"id": "idle", "title": f"{len(idle)} idle terminals", "sub": "Nothing runs in them.",
                         "section": "Windows", "state": "ok",
                         "actions": [{"id": "close", "label": "Close them", "style": "quiet"}]})
        for i in items:
            row = {"id": i.key, "title": i.title, "sub": i.sub, "section": "With no window", "state": "ok",
                   "actions": []}
            if i.stoppable:
                waiting = armed == i.key
                row["actions"].append({"id": "stop", "label": i.ask if waiting else "Stop",
                                       "style": "primary" if waiting else "quiet"})
            rows.append(row)
        if len(rows) > MAX_ROWS:
            over = len(rows) - MAX_ROWS + 1
            rows = rows[:MAX_ROWS - 1] + [{"id": "more", "title": f"and {over} more", "sub": "", "state": "ok",
                                          "actions": []}]
        card = {"type": "list", "id": CARD_ID, "source": SOURCE, "title": "Running now", "rows": rows}
        if windows:
            card["foot"] = "Super+Q closes the window in front."
        if self._blind:
            card["say"] = f"{_BLIND}."
        elif not rows:
            card["say"] = "Nothing is running."
        return card

    def summary(self) -> str:
        """What the pill says beside the card."""
        if self._blind:
            return f"{_BLIND}."
        windows, items = self.counts
        parts = []
        if windows:
            parts.append(f"{windows} window{'s' if windows > 1 else ''}")
        if items:
            parts.append(f"{items} thing{'s' if items > 1 else ''} with no window")
        return f"{' and '.join(parts)}." if parts else "Nothing is running."

    def _window_row(self, w: Window, armed: str) -> dict:
        if w.state == "idle":
            sub = f"idle, in {w.folder}" if w.folder else "idle"
        elif w.state == "busy":
            sub = f"runs {w.what}" if w.what else "has work in it"
        elif w.state == "installing":
            sub = "installing"
        elif w.kind == "session":
            sub = "coding session window; closing it leaves the session running"
        else:
            sub = ""
        if not w.shown:
            sub = f"{sub}, hidden" if sub else "hidden"
        waiting = armed == f"w:{w.address}"
        question = self._question(w)
        close = {"id": "close", "label": question if waiting and question else "Close",
                 "style": "primary" if waiting else "quiet"}
        actions = [{"id": "open", "label": "Show", "style": "quiet"}]
        if w.state != "installing":
            actions.append(close)
        return {"id": f"w:{w.address}", "title": w.name, "sub": sub, "section": "Windows",
                "state": "active" if w.shown and w.focus == 0 else "ok", "actions": actions}

    def row(self, row_id: str) -> Window | Item | None:
        """What a row of the card that was last made stands for."""
        return self._rows.get(row_id)


def unit_title(unit: str) -> str:
    """"app-dev.lizardbyte.app.Sunshine.service" -> "Sunshine"; "my-server.service" -> "my-server"."""
    name = unit.removesuffix(".service")
    if name.startswith("app-"):
        name = name[4:].split("@", 1)[0]
        name = name.replace("\\x2d", "-")
        name = name.rsplit(".", 1)[-1]
    return name or unit


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def _protected(p: procs.Proc) -> bool:
    """A window the agent opened is the person's now (procs.PROTECTED_ARGS), an install is never touched, and helpers
    belong to whatever uses them."""
    args = p.cmdline.split("\0")
    return p.comm in _HELPERS or procs.installer(p) or any(a in procs.PROTECTED_ARGS for a in args)


def _ancestors(pid: int, table: dict[int, procs.Proc]) -> set[int]:
    out: set[int] = set()
    while (p := table.get(pid)) is not None and p.ppid > 1 and p.ppid not in out:
        out.add(p.ppid)
        pid = p.ppid
    return out


def _around_windows(windows: list[Window], table: dict[int, procs.Proc]) -> set[int]:
    """The processes of the windows, what they started, and what started them (a wrapper script): stopping any of
    those could take a window with it."""
    out: set[int] = set()
    for w in windows:
        out |= {w.pid} | procs.descendants(w.pid, table) | _ancestors(w.pid, table)
    return out


def _around_installs(table: dict[int, procs.Proc]) -> set[int]:
    """An install, its hooks, and the sudo and shells above it: none of them is stopped (as in procs.Stopper)."""
    out: set[int] = set()
    for pid, p in table.items():
        if procs.installer(p):
            out |= {pid} | procs.descendants(pid, table) | _ancestors(pid, table)
    return out


def _is_work(p: procs.Proc) -> bool:
    """A multiplexer, or a shell that somebody may type into."""
    return p.comm.startswith(_MULTIPLEXERS) or _interactive_shell(p)


def _holds_work(pid: int, table: dict[int, procs.Proc]) -> bool:
    """Is there, in or under this process, a multiplexer or a shell that somebody may type into?"""
    return any(_is_work(table[one]) for one in {pid} | procs.descendants(pid, table) if one in table)


def _with_children(pids: list[int], table: dict[int, procs.Proc]) -> set[int]:
    out: set[int] = set()
    for pid in pids:
        out |= {pid} | procs.descendants(pid, table)
    return out


def _part_of_an_install(item: Item) -> Outcome:
    return Outcome(False, f"{item.title} is part of an install, and stopping it would leave that half done.")


def _has_work_now(item: Item) -> Outcome:
    return Outcome(False, f"{item.title} has a window or a shell in it now, so I leave it running.")


def _first_up(text: str) -> str:
    return text[:1].upper() + text[1:]


def _zombie(pid: int) -> bool:
    try:
        stat = (procs.PROC / str(pid) / "stat").read_text()
        return stat[stat.rindex(")") + 2:].split()[0] == "Z"
    except (OSError, ValueError, IndexError):
        return True
