"""Plain words for what the agent is doing: the live line above the pill.

agentd feeds every provider event of a turn to a `Narrator`, which answers with the line
to show ("Installing ffmpeg", "Building Passwords, 84 lines") and, when the turn ends, one
sentence for what it changed ("Installed ffmpeg and made Passwords."). A step that touches
the system (sudo, pacman, /etc, a service) is marked "system" and carries the exact
command; a step no restore point can undo (formatting a disk, deleting what "undo" cannot put
back, such as ~/Projects) is marked "irreversible". Nothing here pauses or asks: the marks are only shown.

The narrator also keeps the plan the agent writes for itself (Claude's task list, Codex's plan)
as one table for the desk, and counts what the turn has changed so far.

Pure functions over the events, no I/O except checking whether an app folder exists, reading
a job's title by its id and following the symlinks on the way to what a command deletes, so the
rule table is cheap to test and to extend.
"""

import glob
import json
import math
import os
import re
import shlex
from dataclasses import dataclass, field, replace
from itertools import islice
from pathlib import PurePosixPath

from . import desk, homefiles, jobs, paths

SYSTEM = "system"
IRREVERSIBLE = "irreversible"
UPDATED_STEP = "Updated the system"
_FIRMWARE_WRITES = ("update", "upgrade", "install", "reinstall", "downgrade", "switch-branch", "activate")


@dataclass
class Step:
    text: str                  # present tense for the live line: "Installing ffmpeg"
    done: str | None = None    # past tense for the closing sentence: "Installed ffmpeg"; None = not a change
    risk: str | None = None    # None, SYSTEM or IRREVERSIBLE
    command: str | None = None  # the exact command, shown under a marked step
    # What a change touches, by kind (package, service, file, app), for the turn's running count.
    touched: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # The same line without a web page's words, when `text` has some: what the turn's log keeps.
    plain: str | None = None

    @property
    def changes(self) -> bool:
        return self.done is not None


# -- words --

# What the step of an agent's undo says once it has gone back (the rollback tool, or `bombadil undo`).
UNDID_STEP = "Undid the last change"


PANEL_WORDS = {"browser": "the browser", "terminal": "the terminal", "files": "Files"}

# Verbs Claude and Codex start step descriptions with ("Install ffmpeg package").
_VERBS = {
    "add", "apply", "back", "build", "capture", "change", "check", "clean", "click", "clone", "close",
    "commit", "compile", "compress", "configure", "connect", "convert", "copy", "count", "create", "delete",
    "disable", "display", "download", "edit", "enable", "extract", "fetch", "fill", "find", "fix", "format",
    "generate", "get", "grep", "inspect", "install", "kill", "launch", "lint", "list", "load", "look",
    "make", "mount", "move", "open", "press", "print", "pull", "push", "query", "read", "reload", "remove",
    "rename", "restart", "run", "save", "scan", "scroll", "search", "set", "show", "start", "stop", "sync",
    "take", "test", "uninstall", "unmount", "unpack", "update", "upgrade", "verify", "view", "wait",
    "type", "write", "use", "prepare", "try", "reinstall", "refresh", "resize", "replace", "tail",
}
_DOUBLE = {"run", "set", "get", "put", "stop", "cut", "begin", "plan", "ship", "drop", "grep", "commit",
           "submit", "wrap", "scan", "tap", "log", "pin", "zip", "unzip", "chat", "dig", "map", "swap", "strip"}


def gerund(verb: str) -> str:
    v = verb.lower()
    if v in _DOUBLE:
        return v + v[-1] + "ing"
    if v.endswith("ie"):
        return v[:-2] + "ying"
    if v.endswith("e") and not v.endswith(("ee", "ye", "oe")) and len(v) > 2:
        return v[:-1] + "ing"
    return v + "ing"


def _starts_with_verb(first: str, rest: str) -> bool:
    """("Type check the build" is not somebody typing.)"""
    return first.lower() in _VERBS and not (first.lower() == "type" and rest.lower().startswith("check"))


def from_description(desc: str) -> str | None:
    """'Install ffmpeg package.' -> 'Installing ffmpeg package'; None if it does not start with a verb."""
    desc = " ".join(str(desc).split()).rstrip(".")
    if not desc:
        return None
    first, _, rest = desc.partition(" ")
    if _starts_with_verb(first, rest):
        return (gerund(first).capitalize() + (" " + rest if rest else ""))[:90]
    return None


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _quote(s: str, n: int = 40) -> str:
    s = " ".join(str(s).split())
    return "“" + (s if len(s) <= n else s[: n - 1] + "…") + "”"


def _name(path: str) -> str:
    p = PurePosixPath(str(path).rstrip("/"))
    return p.name or str(path)


def _names(items: list[str], n: int = 2) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) <= n:
        return " and ".join(items)
    return f"{', '.join(items[:n])} and {len(items) - n} more"


def _lines(*texts) -> int:
    return sum(t.count("\n") + (0 if t.endswith("\n") else 1) for t in texts if isinstance(t, str) and t)


def _app_title(title: str) -> str:
    return " ".join(str(title).split())[:40] or "an app"


def _job_title(title) -> str:
    return " ".join(str(title if title is not None else "").split())[:40]


def _timer_title(n) -> str:
    """"Timer, 10 min" for a length the job registry would take, else ""."""
    try:
        ok = not isinstance(n, bool) and 1 <= float(n) <= jobs.MAX_SECONDS
    except (TypeError, ValueError):
        ok = False
    return jobs.timer_title(math.ceil(float(n))) if ok else ""


def _app_exists(title: str) -> bool:
    from . import apps
    try:
        return (paths.apps_dir() / apps.slug(str(title)) / "main.qml").exists()
    except Exception:  # noqa: BLE001 - only decides "Building" or "Changing"
        return False


# -- shell commands --

SYSTEM_PATHS = ("/etc", "/usr", "/boot", "/efi", "/opt", "/var", "/srv", "/lib", "/bin", "/sbin", "/root")
_PKG = {"pacman", "yay", "paru", "pikaur"}
_TRIVIAL = {"cd", "export", "set", "true", "false", ":", "source", ".", "echo", "printf", "unset", "local",
            "test", "[", "exit", "read"}
_WRAPPERS = {"sudo", "doas", "env", "nohup", "time", "nice", "ionice", "stdbuf", "timeout", "exec", "command",
             "builtin", "setsid", "unbuffer", "script"}


_SHELLS = ("bash", "sh", "zsh", "dash")


def _shell_script(argv: list[str]) -> str | None:
    """The script of `bash -c SCRIPT`, `sh -ec SCRIPT`, `bash -e -o pipefail -c SCRIPT`."""
    if not argv or PurePosixPath(argv[0]).name not in _SHELLS:
        return None
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in ("-o", "+o", "-O", "+O"):
            i += 2
        elif a.startswith("--"):
            i += 1
        elif a[:1] in ("-", "+") and len(a) > 1:
            if a[0] == "-" and "c" in a[1:]:
                return argv[i + 1] if i + 1 < len(argv) else None
            i += 1
        else:
            return None   # a script file, not -c
    return None


def _unwrap(command: str) -> str:
    """Codex runs `bash -lc '<cmd>'`; show and read the inner command."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return command
    script = _shell_script(argv)
    return command if script is None else script


_HEREDOC_RE = re.compile(r"""<<(-?)[ \t]*(['"]?)([A-Za-z0-9_.-]+)\2""")


def _split(command: str) -> list[str]:
    """Split on ; && || | & and newlines outside quotes (`sh -c 'a && b'` stays whole, 2>&1 too).
    A heredoc's body is text, not commands: it is left out."""
    parts: list[str] = []
    cur: list[str] = []
    quote = None
    heredocs: list[tuple[str, bool]] = []   # (terminator, <<- strips tabs) waiting for their body
    i, n = 0, len(command)
    while i < n:
        c = command[i]
        if not quote and command.startswith("<<", i) and not command.startswith("<<<", i):
            m = _HEREDOC_RE.match(command, i)
            if m:
                heredocs.append((m.group(3), m.group(1) == "-"))
                cur.append(m.group(0))
                i = m.end()
                continue
        if not quote and c == "\n" and heredocs:
            parts.append("".join(cur))
            cur = []
            j = i + 1
            for word, tabs in heredocs:
                while j < n:
                    end = command.find("\n", j)
                    end = n if end == -1 else end
                    line = command[j:end]
                    j = end + 1
                    if (line.lstrip("\t") if tabs else line) == word:
                        break
            heredocs = []
            i = j
            continue
        if quote:
            cur.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                cur.append(command[i + 1])
                i += 1
            elif c == quote:
                quote = None
        elif c in "'\"":
            quote = c
            cur.append(c)
        elif c == "\\" and i + 1 < n:
            cur += [c, command[i + 1]]
            i += 1
        elif command[i:i + 2] in ("&&", "||"):
            parts.append("".join(cur))
            cur = []
            i += 1
        elif c in ";|\n" or (c == "&" and command[i - 1:i] not in ("<", ">") and command[i + 1:i + 2] != ">"):
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def _words(part: str) -> list[str]:
    try:
        return shlex.split(part, comments=True)
    except ValueError:
        return part.split()


def _segments(command: str) -> list[list[str]]:
    return [argv for argv in map(_words, _split(command.strip())) if argv]


# The shell's own words before a command: `(cd x`, `{ cd x`, `then rm y`.
_SHELL_LEAD_RE = re.compile(r"(?:\s|\(|[{}!](?!\S)|(?:if|then|elif|else|while|until|do|done|fi)(?![^\s(]))*")
# Group 1 is a parenthesis the shell reads: not an escaped one, nor one in quotes or a comment.
_PAREN_RE = re.compile(r"""\\.|'[^']*'|"(?:\\.|[^"\\])*"|(?<!\S)#.*|([()])""", re.DOTALL)


def _scope(part: str) -> tuple[str, int, int, bool]:
    """A simple command without the shell's words around it, how many subshells open before it and close
    after it, and whether it may not run at all (it follows `then`, `do`, `else`)."""
    lead = _SHELL_LEAD_RE.match(part).group(0)
    rest = part[len(lead):]
    depth, ends = 0, []
    for m in _PAREN_RE.finditer(rest):
        if m.group(1) == "(":
            depth += 1
        elif m.group(1) == ")":
            if depth:
                depth -= 1
            else:
                ends.append(m.start(1))
    for i in ends:
        rest = rest[:i] + " " + rest[i + 1:]
    unsure = re.search(r"\b(?:if|then|elif|else|while|until|do)\b", lead) is not None
    return rest, lead.count("("), len(ends), unsure


def _strip_wrappers(argv: list[str]) -> tuple[list[str], bool, str | None]:
    """Drop sudo/env/timeout and VAR=value prefixes; say whether sudo was one of them, and the folder
    `env -C` or `sudo -D` runs the command in."""
    sudo = False
    chdir = None
    i = 0
    while i < len(argv):
        a = argv[i]
        base = PurePosixPath(a).name
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", a):
            i += 1
        elif base in _WRAPPERS:
            sudo = sudo or base in ("sudo", "doas")
            i += 1
            # skip the wrapper's own options (sudo -u root, timeout 30, env -i, nice -n 5)
            while i < len(argv) and (argv[i].startswith("-") or (base == "timeout" and re.match(r"^\d", argv[i]))):
                flag = {"env": "-C", "sudo": "-D"}.get(base)
                if flag and argv[i] in (flag, "--chdir") and i + 1 < len(argv):
                    i += 1
                    chdir = argv[i]
                elif flag and argv[i].startswith("--chdir="):
                    chdir = argv[i].split("=", 1)[1]
                elif flag and argv[i].startswith(flag):
                    chdir = argv[i][2:] or chdir
                if base == "sudo" and argv[i] in ("-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U"):
                    i += 1
                if base == "nice" and argv[i] == "-n":
                    i += 1
                i += 1
        else:
            break
    return argv[i:], sudo, chdir


def _args(argv: list[str]) -> list[str]:
    return [a for a in argv[1:] if not a.startswith("-")]


def _writes_redirect(segment: str) -> list[str]:
    return re.findall(r">>?\s*([^\s;&|]+)", segment)


_REDIRECT_RE = re.compile(r"^(\d*|&)(>>|>\||>&|>|<<<|<<-|<<|<&|<>|<)(.*)$")


def _strip_redirects(argv: list[str]) -> tuple[list[str], list[str]]:
    """(the words of a command without its redirections, the files its output goes to)."""
    words: list[str] = []
    out: list[str] = []
    i = 0
    while i < len(argv):
        m = _REDIRECT_RE.match(argv[i])
        if not m:
            words.append(argv[i])
            i += 1
            continue
        fd, op, target = m.groups()
        if not target and i + 1 < len(argv):
            target = argv[i + 1]
            i += 1
        i += 1
        if op in (">", ">>", ">|") and fd in ("", "1", "&") and target and not target.startswith("&"):
            out.append(target)
    return words, out


def _is_system_path(p: str) -> bool:
    return any(p == s or p.startswith(s + "/") for s in SYSTEM_PATHS)


def _expand_home(p: str) -> str:
    home = str(paths.home())
    return os.path.expanduser(p.replace("${HOME}", home).replace("$HOME", home))


def _is_home_path(p: str, cwd: str | None = None) -> bool:
    """Is this path in the home folder, or above it (/, /home)? A relative path is where the
    command runs: after `cd /tmp` not home, otherwise the agent's own folder, which is."""
    home = str(paths.home())
    p = _expand_home(p)
    if p.startswith(("$", "~")):
        return p.startswith("~")   # ~otheruser is someone's home; $VAR is anyone's guess
    if not p.startswith("/"):
        if cwd is None:
            return True
        p = os.path.join(cwd, p)
    p = os.path.normpath(p)
    if p.rstrip("*").rstrip("/") in ("", "/home"):
        return True   # everything under it, home folders included
    return p == home or p.startswith(home + "/")


def _git_sub(argv: list[str]) -> tuple[str, list[str]]:
    """`git -C repo push -f` -> ("push", ["-f"])."""
    i = 1
    while i < len(argv) and argv[i].startswith("-"):
        i += 2 if argv[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    return (argv[i], argv[i + 1:]) if i < len(argv) else ("", [])


def _short(a: str, letter: str) -> bool:
    """Is `a` a short option cluster (-xf) containing `letter`?"""
    return a.startswith("-") and not a.startswith("--") and letter in a[1:]


def _pkg_step(prog: str, argv: list[str]) -> Step | None:
    flags = "".join(a[1:] for a in argv[1:] if a.startswith("-") and not a.startswith("--"))
    long = {a for a in argv[1:] if a.startswith("--")}
    pkgs = [a for a in _args(argv) if not a.startswith("/") or a.endswith(".pkg.tar.zst")]
    names = [_name(p).split("-")[0] if p.endswith(".pkg.tar.zst") else p for p in pkgs]
    op = argv[1][1:2] if len(argv) > 1 and argv[1].startswith("-") and not argv[1].startswith("--") else ""
    if "--sync" in long:
        op = "S"
    elif "--remove" in long:
        op = "R"
    elif "--upgrade" in long:
        op = "U"
    elif "--query" in long:
        op = "Q"
    aur = " from the AUR" if prog in ("yay", "paru", "pikaur") else ""
    if op in ("S", "U") and ("s" in flags or "i" in flags or "--search" in long or "--info" in long) and op == "S":
        what = _quote(" ".join(pkgs)) if pkgs else "packages"
        return Step(f"Looking up {what}")
    if op in ("S", "U") and names:
        n = _names(names)
        if op == "S" and ("u" in flags or "--sysupgrade" in long):
            # `pacman -Syu ffmpeg` installs ffmpeg and brings every other package up to date (the
            # only supported way to install on Arch). The line says so: it is not a quiet install.
            return Step(f"Updating the system and installing {n}{aur}", f"Updated the system and installed {n}",
                        touched={"package": tuple(names)})
        return Step(f"Installing {n}{aur}", f"Installed {n}", touched={"package": tuple(names)})
    if op == "S" and ("u" in flags or "--sysupgrade" in long):
        return Step("Updating the system", "Updated the system")
    if op == "S" and "y" in flags:
        return Step("Refreshing the package lists")
    if op == "S" and "c" in flags:
        return Step("Clearing the package cache", "Cleared the package cache")
    if op == "R" and names:
        n = _names(names)
        return Step(f"Removing {n}", f"Removed {n}", touched={"package": tuple(names)})
    if op in ("Q", "F", "T", "D"):
        return Step("Checking installed packages")
    if not op and prog in ("yay", "paru") and not pkgs:
        return Step("Updating the system", "Updated the system")
    return None


def _unit(u: str) -> str:
    return u.removesuffix(".service").removesuffix(".socket").removesuffix(".timer")


def _systemctl_step(argv: list[str]) -> Step | None:
    args = _args(argv)
    user = "--user" in argv
    if not args:
        return Step("Checking services")
    verb, units = args[0], [_unit(u) for u in args[1:]]
    n = _names(units)
    now = "--now" in argv
    words = {
        "start": ("Starting", "Started"), "stop": ("Stopping", "Stopped"),
        "restart": ("Restarting", "Restarted"), "reload": ("Reloading", "Reloaded"),
        "try-restart": ("Restarting", "Restarted"), "reload-or-restart": ("Restarting", "Restarted"),
        "enable": ("Turning on", "Turned on") if now else ("Enabling", "Enabled"),
        "disable": ("Turning off", "Turned off") if now else ("Disabling", "Disabled"),
        "mask": ("Blocking", "Blocked"), "unmask": ("Unblocking", "Unblocked"),
    }
    if verb in ("reboot",):
        return Step("Restarting the computer", "Restarted the computer")
    if verb in ("poweroff", "halt"):
        return Step("Shutting down", "Shut down")
    if verb in ("suspend", "hibernate"):
        return Step("Going to sleep")
    if verb == "daemon-reload":
        return Step("Reloading service settings", "Reloaded service settings")
    if verb in words and n:
        now_w, past = words[verb]
        return Step(f"{now_w} {n}", f"{past} {n}", None if user else SYSTEM,
                    touched={"service": tuple(units)})
    if verb in ("status", "is-active", "is-enabled", "list-units", "list-unit-files", "show", "cat"):
        return Step(f"Checking {n}" if n else "Checking services")
    return None


_DEV_SAFE = ("/dev/null", "/dev/zero", "/dev/stdout", "/dev/stderr", "/dev/random", "/dev/urandom")
_SFDISK_READ = {"-l", "--list", "-d", "--dump", "-J", "--json", "-s", "--show-size", "-g", "--show-geometry",
                "-F", "--list-free", "-V", "--verify", "-v", "--version", "-h", "--help", "-b", "--backup"}


def _dd_of(argv: list[str]) -> str | None:
    return next((a.split("=", 1)[1] for a in argv if a.startswith("of=")), None)


def _find_paths(argv: list[str]) -> list[str]:
    """find's starting points: the arguments before its first test or action."""
    out = []
    for a in argv[1:]:
        if a in ("-H", "-L", "-P") and not out:
            continue
        if a.startswith(("-", "(", "!")) or a == ")":
            break
        out.append(a)
    return out or ["."]


def _within(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder + "/")


def _either(*places: str | None) -> tuple[str | None, ...]:
    """The folders a shell may be in; too many to keep track of is one nobody knows."""
    out = tuple(dict.fromkeys(places))
    return out if len(out) <= 8 else (None,)


@dataclass
class Cwd:
    """The folder the agent's shell is in, as far as its commands show: it outlives the command."""
    # () until something changes directory: where it started, home. Then each folder it may be in; None among
    # them is one the narrator could not follow.
    at: tuple[str | None, ...] = ()

    def new_call(self) -> None:
        """A shell that ended a command outside home may be back where it started."""
        home = str(paths.home())
        if any(p is not None and not _within(p, home) for p in self.at):
            self.at = _either(*self.at, home)


_PWD_RE = re.compile(r"\$\{PWD\}|\$PWD(?!\w)|\$\(pwd\)")


def _moved(at: tuple[str | None, ...], to: str | None) -> tuple[str | None, ...]:
    """Where a shell that may be in `at` is after changing to the folder `to`; None, or one that cannot be
    read from the words, leaves it in a folder nobody can name."""
    to = None if to is None else _expand_home(_PWD_RE.sub(".", to))
    if to is None or to.startswith(("$", "~", "`")):
        return (None,)
    return _either(*(os.path.normpath(os.path.join(base or "/", to)) if base or to.startswith("/") else None
                     for base in at or (str(paths.home()),)))


def _cd_target(argv: list[str]) -> str | None:
    """The folder `cd` or `pushd` names; None when the words do not say (`cd -`, `pushd +1`, and a bare
    `pushd`, which swaps two folders)."""
    args = [a for a in argv[1:] if a not in ("-L", "-P", "-e", "-@", "--")]
    if not args:
        return "~" if PurePosixPath(argv[0]).name == "cd" else None
    return args[0] if len(args) == 1 and not args[0].startswith(("-", "+")) else None


def _lands(path: str, follow: bool) -> tuple[str, list[str]]:
    """Where an absolute path leads once the symlinks on the way are followed: the part before any pattern,
    and the pattern's parts. The last name stays as it is (removing a link removes only the link) unless
    `follow`, a trailing slash or a pattern goes through it."""
    parts = path.split("/")
    cut = next((i for i, part in enumerate(parts) if any(c in part for c in "*?[")), len(parts))
    head, pattern = "/".join(parts[:cut]) or "/", parts[cut:]
    folder, name = os.path.split(head)
    try:
        if follow or pattern or name in ("", ".", ".."):
            return os.path.realpath(head), pattern
        return os.path.join(os.path.realpath(folder), name), pattern
    except (OSError, ValueError):
        return os.path.normpath(head), pattern


def _on_volume_of(path: str, home: str) -> bool:
    """Is `path` (or the nearest folder above it that is there) on home's own volume? The restore points of
    /home hold nothing of another disk, a mount or a subvolume inside it."""
    try:
        volume = os.stat(home).st_dev
    except OSError:
        return True
    while path != os.path.dirname(path):
        try:
            return os.lstat(path).st_dev == volume
        except (OSError, ValueError):
            path = os.path.dirname(path)
    return True


MOUNTINFO = "/proc/self/mountinfo"


def _holds_a_volume(folder: str) -> bool:
    """Is something mounted inside `folder`, or a subvolume one step down? No restore point of /home holds what is
    there. One further down is missed."""
    try:
        with open(MOUNTINFO) as f:
            points = [re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), line.split()[4]) for line in f]
        if any(point.startswith(folder.rstrip("/") + "/") for point in points):
            return True
        volume = os.stat(folder).st_dev
        with os.scandir(folder) as entries:
            return any(e.is_dir(follow_symlinks=False) and os.lstat(e.path).st_dev != volume for e in entries)
    except (OSError, IndexError, ValueError):
        return False


def _undo_brings_back(real: str, pattern: list[str], recursive: bool) -> bool:
    """Can "undo" bring back what deleting there takes (`real` and `pattern` as _lands gives them)? Only what
    the restore points of /home hold and put back (homefiles.py): a file or folder of your own, not caches,
    databases, secrets, apps' data or the Projects folder. Where it cannot tell (a variable, a pattern over
    the whole home), no."""
    home = os.path.realpath(paths.home())
    if any(c in os.path.join(real, *pattern) for c in "$`{") or ".." in pattern:
        return False
    if not real.startswith(home + "/") or not _on_volume_of(real, home):
        return False    # out of home, another volume, or home itself (`~/*` reaches Projects too)
    parts = real[len(home) + 1:].split("/")
    recursive = recursive or bool(pattern)      # anything in that folder the pattern takes, folders too
    if any(part.startswith(".") for part in parts):
        if recursive:
            return False    # a hidden folder holds caches and databases, which are not put back
    elif recursive and parts[0] == "Apps" and len(parts) <= 2:
        return False    # an app's data is in it
    if recursive and _holds_a_volume(real):
        return False    # another disk or a subvolume inside it
    return not homefiles.skipped("u/" + "/".join(parts), recursive)


def _gone_for_good(target: str, cwd: str | None, recursive: bool, covered: bool, follow: bool) -> bool:
    """Does deleting `target` from the folder `cwd` take something of home's for good? `cwd` None is a folder
    the narrator could not follow: what a relative path names there is not known to come back. `covered`:
    there are restore points of /home."""
    target = _PWD_RE.sub(".", target)
    p = _expand_home(target)
    if p.startswith("$"):
        return False    # $VAR is anyone's guess
    if p.startswith("~"):
        return True     # someone's home
    if not p.startswith("/"):
        if cwd is None:
            return True
        p = os.path.join(cwd, p)
    real, pattern = _lands(p, follow)
    if not (_is_home_path(target, cwd) or _is_home_path(os.path.join(real, *pattern))):
        return False    # neither as written nor where the links lead is it in home
    return not (covered and _undo_brings_back(real, pattern, recursive))


def _irreversible(prog: str, argv: list[str], segment: str, at: tuple[str | None, ...] = (),
                  covered: bool = False) -> bool:
    if prog.startswith("mkfs") or prog in ("blkdiscard", "shred", "mkswap"):
        return True
    # No restore point takes a firmware write back.
    if prog == "fwupdmgr" and _args(argv)[:1] and _args(argv)[0] in _FIRMWARE_WRITES:
        return True
    if prog == "wipefs":
        return any(a in ("--all", "--offset") or a.startswith("--offset=") or _short(a, "a") or _short(a, "o")
                   for a in argv[1:])
    if prog == "dd":
        of = _dd_of(argv)
        return bool(of and of.startswith("/dev/") and of not in _DEV_SAFE)
    if prog == "sgdisk" and any(a in ("-Z", "--zap-all", "-o", "--clear", "-z", "--zap", "--delete")
                                or re.match(r"^-d\d*$", a) for a in argv[1:]):
        return True
    if prog == "sfdisk":
        if "--delete" in argv:
            return True
        # Without a flag that only reads, sfdisk writes the table it reads on stdin.
        return not any(a in _SFDISK_READ for a in argv[1:]) and any(a.startswith("/dev/") for a in argv[1:])
    if prog == "parted" and re.search(r"\b(mklabel|mktable|rm)\b", segment):
        return True
    if prog == "cryptsetup" and re.search(r"\b(luksFormat|erase|luksErase)\b", segment):
        return True
    if prog == "rm" or (prog == "find" and ("-delete" in argv or any(
            a in ("-exec", "-execdir", "-ok", "-okdir") and PurePosixPath(argv[i + 1] if i + 1 < len(argv) else "").name == "rm"
            for i, a in enumerate(argv)))):
        targets = _args(argv) if prog == "rm" else _find_paths(argv)
        recursive = prog == "find" or any(a == "--recursive" or _short(a, "r") or _short(a, "R") for a in argv[1:])
        follow = prog == "find" and any(a in ("-H", "-L", "-follow") for a in argv[1:])
        return any(_gone_for_good(t, cwd, recursive, covered, follow)
                   for t in targets for cwd in at or (str(paths.home()),))
    if prog == "git":
        sub, rest = _git_sub(argv)
        if sub == "push":
            return any(a in ("--force", "--mirror", "--delete", "--prune") or a.startswith(("--force", "+", ":"))
                       or _short(a, "f") or _short(a, "d") for a in rest)
        if sub == "clean":
            return any(a == "--force" or _short(a, "f") for a in rest)
        if sub == "reset":
            return "--hard" in rest
    return False


_PRINTING = ("lp", "lpr", "bombadil-print")


def _printer_step(argv: list[str]) -> Step | None:
    """Adding or taking away a printer: a change to the system, named after the printer ("Setting up Office MFP")."""
    for flag, doing, done in (("-x", "Removing the printer", "Removed the printer"), ("-p", "Setting up", "Set up")):
        for i, word in enumerate(argv[1:], 1):
            name = argv[i + 1] if word == flag and i + 1 < len(argv) else word[2:] if word.startswith(flag) else ""
            if name:
                name = name.replace("_", " ")
                return Step(f"{doing} {name}", f"{done} {name}", SYSTEM)
    if "-d" in argv:
        return Step("Choosing the default printer", "Chose the default printer", SYSTEM)
    return None


def _command_step(argv: list[str], segment: str, description: str | None) -> Step | None:
    """The step for one simple command, or None when it is not one we have words for."""
    prog = PurePosixPath(argv[0]).name
    args = _args(argv)
    a0 = args[0] if args else ""
    if prog == "bombadil-update":
        name = args[1] if len(args) > 1 else "a program"
        if a0 == "aur-diff":
            return Step(f"Reading the AUR recipe for {name}")
        if a0 == "aur-build":
            return Step(f"Building {name} from the AUR", f"Built {name} from the AUR", SYSTEM)
        return Step("Updating the system", UPDATED_STEP, SYSTEM)
    if prog == "lpadmin":
        return _printer_step(argv)
    if prog in _PRINTING:
        files = [a for a in args if PurePosixPath(a).suffix]
        return Step(f"Printing {_name(files[-1])}" if files else "Printing")
    if prog in ("lpstat", "lpinfo", "ippfind"):
        return Step("Looking at the printers")
    if prog in ("bombadil-scan", "scanimage"):
        listing = prog == "scanimage" and any(a in ("-L", "--list-devices", "-A", "--all-options", "-f") for a in argv[1:])
        return Step("Looking for scanners" if listing else "Scanning")
    if prog == "fwupdmgr" and a0 in _FIRMWARE_WRITES:
        return Step("Updating the firmware", "Updated the firmware", IRREVERSIBLE)
    if prog in _PKG:
        return _pkg_step(prog, argv)
    if prog == "systemctl":
        return _systemctl_step(argv)
    if prog in ("pip", "pip3", "pipx", "uv", "npm", "pnpm", "yarn", "cargo", "flatpak", "gem", "go") or (
            prog.startswith("python") and argv[1:3] == ["-m", "pip"]):
        rest = args
        if prog.startswith("python"):
            rest = _args(argv[2:])
        if prog == "uv" and rest[:1] == ["pip"]:
            rest = rest[1:]
        if rest[:1] in (["install"], ["i"], ["add"]):
            if "-r" in argv or "--requirement" in argv or "-e" in argv:
                return Step("Installing dependencies", "Installed dependencies")
            pk = [r for r in rest[1:] if (not r.startswith(".") and "/" not in r) or r.startswith("git+")]
            if prog == "flatpak":
                pk = [p.split(".")[-1] for p in pk if p not in ("flathub",)]
            if pk:
                n = _names(pk)
                return Step(f"Installing {n}", f"Installed {n}", touched={"package": tuple(pk)})
            return Step("Installing dependencies", "Installed dependencies")
        if rest[:1] in (["uninstall"], ["remove"], ["rm"]) and rest[1:]:
            n = _names(rest[1:])
            return Step(f"Removing {n}", f"Removed {n}", touched={"package": tuple(rest[1:])})
        if rest[:2] == ["run", "build"] or rest[:1] == ["build"]:
            return Step("Building", "Built it")
        if rest[:1] == ["test"] or rest[:2] == ["run", "test"]:
            return Step("Running the tests")
        return None
    if prog == "git":
        a0, rest = _git_sub(argv)
        rest = [a for a in rest if not a.startswith("-")]
        if a0 == "clone" and rest:
            repo = _name(rest[0]).removesuffix(".git")
            return Step(f"Downloading {repo}", f"Downloaded {repo}")
        if a0 == "grep" and rest:
            return Step(f"Searching for {_quote(rest[0])}")
        return {"ls-files": Step("Looking through files"),
                "pull": Step("Pulling changes", "Pulled changes"), "push": Step("Pushing changes"),
                "commit": Step("Saving a version", "Saved a version"), "status": Step("Checking changes"),
                "diff": Step("Looking at changes"), "log": Step("Reading the history"),
                "checkout": Step("Switching versions", "Switched versions"),
                "switch": Step("Switching versions", "Switched versions"),
                "reset": Step("Resetting changes", "Reset changes"),
                "init": Step("Starting a repository", "Started a repository")}.get(a0)
    if prog in ("curl", "wget", "aria2c", "xh", "http", "https"):
        url = _url_arg(argv)
        host = _host(url) or "the web"
        short = "".join(a[1:] for a in argv[1:] if a.startswith("-") and not a.startswith("--"))
        out = ("o" in short or "O" in short or "--output" in argv or "--remote-name" in argv
               or prog in ("wget", "aria2c") or ">" in segment)
        if out:
            fname = _name(url.split("?")[0]) if "/" in re.sub(r"^\w+://", "", url) else host
            fname = fname or host
            return Step(f"Downloading {fname}", f"Downloaded {fname}")
        return Step(f"Fetching {host}")
    if prog in ("mkdir",) and args:
        return Step(f"Making the {_name(args[-1])} folder", f"Made the {_name(args[-1])} folder")
    if prog in ("rm", "rmdir", "trash", "trash-put", "gio") and args:
        targets = args[1:] if prog == "gio" else args
        what = _name(targets[0]) if len(targets) == 1 else f"{len(targets)} files"
        return Step(f"Deleting {what}", f"Deleted {what}")
    if prog in ("mv", "cp", "rsync", "install") and len(args) >= 2:
        verb = {"mv": ("Moving", "Moved"), "cp": ("Copying", "Copied"), "rsync": ("Copying", "Copied"),
                "install": ("Installing", "Installed")}[prog]
        what = _name(args[0]) if len(args) == 2 else f"{len(args) - 1} files"
        return Step(f"{verb[0]} {what}", f"{verb[1]} {what}")
    if prog in ("ln",) and args:
        return Step(f"Linking {_name(args[-1])}", f"Linked {_name(args[-1])}")
    if prog in ("chmod", "chown", "chgrp", "setfacl") and len(args) >= 2:
        return Step(f"Changing permissions on {_name(args[-1])}", f"Changed permissions on {_name(args[-1])}")
    if prog == "touch" and args:
        return Step(f"Creating {_name(args[0])}", f"Created {_name(args[0])}")
    if prog in ("tee",) and args:
        return Step(f"Writing {_name(args[-1])}", f"Wrote {_name(args[-1])}")
    if prog == "sed" and ("-i" in argv or any(a.startswith("-i") for a in argv)) and args:
        return Step(f"Editing {_name(args[-1])}", f"Edited {_name(args[-1])}")
    if prog in _READ_PROGS:
        # sed -n, nl and their like are how Codex reads a file: it has no Read tool.
        files = _read_files(prog, argv)
        return Step(f"Reading {_name(files[-1])}") if files else None
    if prog in ("wc", "file", "stat") and args:
        return Step(f"Reading {_name(args[-1])}")
    if prog == "rg" and "--files" in argv:
        return Step("Looking through files")   # a listing of the files, not a search of them
    if prog in ("grep", "rg", "ag", "egrep", "fgrep", "ack") and args:
        return Step(f"Searching for {_quote(args[0])}")
    if prog in ("ls", "find", "fd", "tree", "locate", "exa", "eza"):
        return Step("Looking through files")
    if prog in ("du", "df", "ncdu", "duf"):
        return Step("Checking disk space")
    if prog in ("free", "vmstat"):
        return Step("Checking memory")
    if prog in ("ps", "top", "htop", "btop", "pgrep", "pidof", "lsof", "fuser", "pstree"):
        return Step("Checking what is running")
    if prog in ("kill", "pkill", "killall"):
        what = next((a for a in args if not a.isdigit()), "a process")
        return Step(f"Stopping {what}", f"Stopped {what}")
    if prog in ("lsblk", "blkid", "fdisk", "gdisk", "parted", "sgdisk", "sfdisk", "smartctl", "findmnt"):
        if not _irreversible(prog, argv, segment):
            return Step("Looking at the disks")
        dev = next((_name(a) for a in args if a.startswith("/dev/")), "a disk")
        return Step(f"Changing the partitions on {dev}", f"Changed the partitions on {dev}")
    if prog in ("mount", "umount"):
        return Step("Mounting a disk" if prog == "mount" else "Unmounting a disk", None, SYSTEM)
    if prog == "nmcli":
        if "connect" in args and "wifi" in args:
            ssid = args[args.index("connect") + 1] if args.index("connect") + 1 < len(args) else "Wi-Fi"
            return Step(f"Connecting to {ssid}", f"Connected to {ssid}", SYSTEM)
        if a0 in ("connection", "con", "c") and args[1:2] and args[1] in ("modify", "mod", "add", "delete", "up", "down"):
            return Step("Changing network settings", "Changed network settings", SYSTEM)
        return Step("Checking the network")
    if prog in ("ping", "ip", "ss", "netstat", "dig", "nslookup", "host", "traceroute", "resolvectl"):
        return Step("Checking the network")
    if prog in ("journalctl", "dmesg"):
        return Step("Reading the system log")
    if prog in ("hostnamectl", "timedatectl", "localectl") and len(args) > 1:
        return Step("Changing system settings", "Changed system settings", SYSTEM)
    if prog in ("tar", "unzip", "7z", "unrar", "gunzip", "xz", "zstd", "bsdtar"):
        creating = prog == "tar" and any("c" in a for a in argv[1:2] if not a.startswith("--"))
        target = _name(args[0]) if args else "an archive"
        if creating:
            return Step(f"Packing {target}", f"Packed {target}")
        return Step(f"Unpacking {target}", f"Unpacked {target}")
    if prog in ("make", "cmake", "ninja", "meson", "makepkg", "gcc", "g++", "clang", "rustc", "javac", "tsc"):
        if prog == "makepkg" and ("-i" in argv or "-si" in argv or "-sri" in argv):
            return Step("Building and installing a package", "Built and installed a package", SYSTEM)
        return Step("Building", "Built it")
    if prog == "docker" or prog == "podman":
        return {"pull": Step("Downloading a container image", "Downloaded a container image"),
                "build": Step("Building a container image", "Built a container image"),
                "run": Step("Starting a container", "Started a container"),
                "compose": Step("Starting containers", "Started containers"),
                "stop": Step("Stopping a container", "Stopped a container"),
                "rm": Step("Removing a container", "Removed a container")}.get(a0, Step("Checking containers"))
    if prog in ("python", "python3", "node", "deno", "bun", "ruby", "perl", "bash", "sh", "zsh", "lua"):
        script = next((a for a in argv[1:] if not a.startswith("-") and "/" in a or a.endswith((".py", ".js", ".sh"))), "")
        if script:
            return Step(f"Running {_name(script)}")
        return Step(from_description(description) or "Running a script") if description else Step("Running a script")
    if prog in ("hyprctl",):
        if a0 == "reload":
            return Step("Reloading the desktop settings", "Reloaded the desktop settings")
        if a0 in ("dispatch", "keyword", "eval"):
            return Step("Arranging the desktop")
        return Step("Checking the desktop")
    if prog in ("grim", "slurp"):
        return Step("Looking at the screen")
    if prog in ("notify-send",):
        return Step("Sending a notification")
    if prog in ("wpctl", "pactl", "amixer", "pamixer"):
        changing = any(a.startswith("set") for a in args)
        return Step("Changing the volume", "Changed the volume") if changing else Step("Checking the sound")
    if prog in ("brightnessctl", "light"):
        return Step("Changing the brightness", "Changed the brightness") if "set" in args or "-S" in argv else Step("Checking the brightness")
    # The agent is told to use these two (providers.base_prompt); the rest a laptop has beside its screen's light.
    if argv[1:] == [] and prog in ("bombadil-lock", "bombadil-sleep"):
        return (Step("Locking the screen", "Locked the screen") if prog == "bombadil-lock"
                else Step("Putting the computer to sleep", "Put the computer to sleep"))
    if prog == "powerprofilesctl":
        return (Step("Changing the power setting", "Changed the power setting") if a0 == "set"
                else Step("Checking the power setting"))
    if prog == "bluetoothctl" or prog == "rfkill" and "bluetooth" in args:
        return (Step("Changing the Bluetooth settings", "Changed the Bluetooth settings")
                if a0 in ("power", "pair", "trust", "connect", "disconnect", "remove", "block", "unblock")
                else Step("Checking Bluetooth"))
    if prog in ("bombadil-app",):
        name = args[1] if len(args) > 1 else ""
        verb = {"check": "Checking", "run": "Opening", "show": "Opening", "close": "Closing", "status": "Checking"}.get(a0)
        if verb and name:
            return Step(f"{verb} {name}")
    if prog in ("bombadil",) and a0 == "undo":
        return Step("Undoing the last change", UNDID_STEP)
    if prog in ("bombadil",) and a0 == "redo":
        return Step("Putting it back", "Took the undo back")
    if prog in ("bombadil",) and a0 == "fix" and len(args) > 1:
        steps = {"logs": ("Reading what failed", "Read what failed"), "start": ("Getting Bombadil's source", None),
                 "check": ("Testing the fix", "Tested the fix"), "apply": ("Putting the fix in", "Got the fix ready"),
                 "undo": ("Taking the fix out", "Took the fix out"), "send": ("Getting the fix ready to send", None)}
        if args[1] in steps:
            now, done = steps[args[1]]
            return Step(now, done) if done else Step(now)
    if prog in ("bombadil",) and a0 in ("model", "effort"):
        return (Step(f"Changing the {a0}", f"Changed the {a0}") if len(args) > 1
                else Step(f"Checking the {a0}"))
    if prog in ("snapper",):
        return Step("Checking restore points")
    if prog in ("reboot",):
        return Step("Restarting the computer", "Restarted the computer")
    if prog in ("poweroff", "shutdown", "halt"):
        return Step("Shutting down", "Shut down")
    if prog in ("which", "type", "whereis", "command"):
        return Step(f"Checking for {a0}" if a0 else "Checking what is installed")
    if prog in ("xdg-open", "chromium", "google-chrome", "firefox"):
        return Step("Opening the browser" if prog != "xdg-open" else "Opening a file")
    if prog in ("sleep", "wait"):
        return Step("Waiting")
    if prog in ("useradd", "usermod", "userdel", "passwd", "groupadd", "gpasswd", "chpasswd"):
        return Step("Changing user accounts", "Changed user accounts", SYSTEM)
    if prog in ("modprobe", "rmmod", "insmod", "sysctl") and args:
        return Step("Changing kernel settings", "Changed kernel settings", SYSTEM)
    if prog in ("grub-mkconfig", "grub-install", "mkinitcpio", "bootctl", "efibootmgr"):
        return Step("Updating the boot setup", "Updated the boot setup", SYSTEM)
    if prog in ("ufw", "iptables", "nft", "firewall-cmd"):
        return Step("Changing the firewall", "Changed the firewall", SYSTEM)
    if prog.startswith("mkfs") or prog in ("wipefs", "blkdiscard", "shred", "dd", "cryptsetup", "mkswap"):
        return _disk_step(prog, argv, args, segment)
    return None


def _disk_step(prog: str, argv: list[str], args: list[str], segment: str) -> Step:
    dev = args[-1] if args else "a disk"
    if prog.startswith("mkfs"):
        return Step(f"Formatting {dev}", f"Formatted {dev}")
    if prog == "mkswap":
        return Step(f"Making swap on {dev}", f"Made swap on {dev}")
    if prog == "wipefs":
        if _irreversible(prog, argv, segment):
            return Step(f"Erasing {dev}", f"Erased {dev}")
        return Step("Looking at the disks")
    if prog == "blkdiscard":
        return Step(f"Erasing {dev}", f"Erased {dev}")
    if prog == "shred":
        what = _name(dev) if len(args) == 1 else f"{len(args)} files"
        return Step(f"Wiping {what}", f"Wiped {what}")
    if prog == "dd":
        of = _dd_of(argv)
        src = next((a.split("=", 1)[1] for a in argv if a.startswith("if=")), "")
        if not of or of in _DEV_SAFE:
            return Step(f"Reading {src}" if src else "Copying data")
        if of.startswith("/dev/"):
            what = f"{_name(src)} to" if src and not src.startswith("/dev/") else "to"
            return Step(f"Writing {what} {of}", f"Wrote {what} {of}")
        return Step(f"Writing {_name(of)}", f"Wrote {_name(of)}")
    # cryptsetup
    action = args[0] if args else ""
    target = args[1] if len(args) > 1 else "a disk"
    if action == "luksFormat":
        return Step(f"Encrypting {target}", f"Encrypted {target}")
    if action in ("erase", "luksErase"):
        return Step(f"Erasing the keys of {target}", f"Erased the keys of {target}")
    if action in ("open", "luksOpen"):
        return Step(f"Unlocking {target}")
    if action in ("close", "luksClose"):
        return Step(f"Locking {target}")
    if action in ("status", "luksDump", "isLuks", "tcryptDump", "benchmark"):
        return Step("Looking at the disks")
    return Step("Changing disk encryption", "Changed disk encryption")


_VALUE_OPTS = {  # download tools' options that take a value: never the address
    "-u", "--user", "-H", "--header", "-d", "--data", "--data-raw", "--data-binary", "--data-urlencode",
    "--data-ascii", "--json", "-o", "--output", "-X", "--request", "-A", "--user-agent", "-e", "--referer",
    "-b", "--cookie", "-c", "--cookie-jar", "-F", "--form", "-T", "--upload-file", "-x", "--proxy",
    "-U", "--proxy-user", "--oauth2-bearer", "-K", "--config", "-w", "--write-out", "-m", "--max-time",
    "--connect-timeout", "-r", "--range", "-E", "--cert", "--key", "--cacert", "--resolve", "--retry",
    "-C", "--continue-at", "-O", "-P", "--directory-prefix", "--password", "--http-user", "--http-password",
    "--post-data", "--body-data", "--load-cookies", "--save-cookies", "-a", "--auth", "--session",
}
_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


def _url_arg(argv: list[str]) -> str:
    """The address a download command fetches: an argument with a scheme, else the first
    one that is not an option's value (a user:password, a header) or an HTTP method."""
    plain = []
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--url" and i + 1 < len(argv):
            return argv[i + 1]
        if a in _VALUE_OPTS:
            i += 2
            continue
        if not a.startswith("-") and a not in _METHODS:
            plain.append(a)
        i += 1
    return next((a for a in plain if re.match(r"^(https?|ftp)://", a)), plain[0] if plain else "")


def _host(url: str) -> str:
    """'https://user:secret@api.example.com/v1' -> 'api.example.com'. Never a credential."""
    rest = re.sub(r"^\w+://", "", str(url)).split("/")[0].split("?")[0]
    rest = rest.rsplit("@", 1)[-1]
    return rest if re.fullmatch(r"[\w.:\[\]-]+", rest) else ""


def _changed_paths(prog: str, argv: list[str]) -> list[str]:
    """The paths a file command changes: a copy's destination, not its source; sed's files
    only with -i."""
    args = _args(argv)
    if prog in ("cp", "ln", "install", "rsync"):
        target = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a in ("-t", "--target-directory")),
                      next((a.split("=", 1)[1] for a in argv if a.startswith("--target-directory=")), None))
        return [target] if target else args[-1:]
    if prog == "sed":
        if not any(a == "--in-place" or a.startswith("--in-place=") or _short(a, "i") for a in argv[1:]):
            return []
        return args if any(a in ("-e", "-f", "--expression", "--file") for a in argv) else args[1:]
    if prog in ("tee", "mv", "rm", "rmdir", "chmod", "chown", "chgrp", "touch", "mkdir", "truncate"):
        return args
    return []


def _touched_files(prog: str, argv: list[str]) -> list[str]:
    """The files a command that changes files touches, for the turn's count: what it makes,
    moves, deletes or edits, never the mode or owner it sets or the place a move ends up."""
    args = _args(argv)
    if prog in ("chmod", "chown", "chgrp", "setfacl"):
        found = args[1:]
    elif prog == "mv":
        found = args[:-1] if len(args) > 1 else args
    elif prog in ("trash", "trash-put"):
        found = args
    elif prog == "gio":
        found = args[1:]
    else:
        found = _changed_paths(prog, argv)
    return [p for p in found if not p.startswith("/dev/")]


def shell_step(command: str, description: str | None = None, covered: bool = False,
               shell: Cwd | None = None) -> Step:
    """The step for a shell command, from the main command in it. `covered`: undo can put your files back.
    `shell`: the folder the agent's shell is in, which a `cd` here changes for its next command."""
    # Only a command that is one `bash -c` and nothing else: what follows one must be read too.
    inner = _unwrap(command) if len(_split(command.strip())) == 1 else command
    shell = Cwd() if shell is None else shell
    best: Step | None = None
    sudo_any = False
    system = False
    irreversible = False
    touched: dict[str, list[str]] = {}   # every segment's, not only the one the line names
    at = shell.at                           # where relative paths point (Cwd.at)
    outside: list[tuple[str | None, ...]] = []   # `at` as it was outside each `(` still open
    pushed: list[tuple[str | None, ...]] = []    # pushd's stack
    closing = 0
    talk = ""                   # the line for a plain edit of persona.toml or of the memory
    for part in _split(inner.strip()):
        while closing and outside:      # the `)` after the command before: its `cd` ends with the subshell
            at, closing = outside.pop(), closing - 1
        part, opening, closing, unsure = _scope(part)
        outside += [at] * opening
        segment_argv = _words(part)
        words, writes = _strip_redirects(segment_argv)
        argv, sudo, chdir = _strip_wrappers(words)
        sudo_any = sudo_any or sudo
        if not argv:
            continue
        prog = PurePosixPath(argv[0]).name
        segment = " ".join(segment_argv)
        if prog in ("cd", "pushd", "popd"):
            if prog == "popd":
                to = pushed.pop() if pushed and len(argv) == 1 else (None,)
            else:
                if prog == "pushd":
                    pushed.append(at)
                to = _moved(at, _cd_target(argv))
            # After `then` or `do` it may not run: either folder, then.
            at = _either(*(at or (str(paths.home()),)), *to) if unsure else to
            continue
        here = at if chdir is None else _moved(at, chdir)
        cwd = here[0] if len(here) == 1 else None
        if prog in _PERSONA_PROGS:
            targets = _shell_targets(prog, argv, writes)
            mine = [t for t in targets if _is_persona(t, cwd, tmp=True) or _is_memory(t, cwd)]
            if mine and len(mine) == len(targets) and not sudo:
                # It changes nothing but how Bombadil talks, or what it remembers.
                talk = MEMORY_STEP if any(_is_memory(t, cwd) for t in mine) else PERSONA_STEP
                continue
            if mine and len(mine) < len(targets):
                # It changes something else too: that is narrated as if persona.toml were not there,
                # with its own words, flags, command and Undo.
                writes = [w for w in writes if w not in mine]
                if prog in ("tee", "sed"):
                    argv = [a for a in argv if a not in mine]
        if _irreversible(prog, argv, segment, here, covered):
            irreversible = True
        if prog in _PKG and any(a.startswith(("-S", "-R", "-U", "--sync", "--remove", "--upgrade"))
                                and not re.match(r"^-S[si]", a) for a in argv[1:]):
            system = True
        if any(_is_system_path(p) for p in _writes_redirect(segment) + writes):
            system = True
        if any(_is_system_path(p) for p in _changed_paths(prog, argv)):
            system = True
        files = [w for w in writes if not w.startswith("/dev/")]
        if prog in _TRIVIAL and best is None and not (files and prog in ("echo", "printf")):
            continue
        script = " ".join(argv[1:]) if prog == "eval" else _shell_script(argv)
        if script is not None:
            # `sudo sh -c '...'`: read the script inside. It starts in this folder.
            child = Cwd(here)
            step = shell_step(script, description, covered, child)
            irreversible = irreversible or step.risk == IRREVERSIBLE
            system = system or step.risk == SYSTEM
            if prog == "eval":
                at = child.at       # eval runs in this shell: its `cd` stays
                step = step if step.changes else None
        else:
            step = _command_step(argv, segment, description)
            if step is not None and step.changes and "file" not in step.touched:
                found = _touched_files(prog, argv)
                if found:
                    step.touched = {**step.touched, "file": tuple(found)}
        if files and (prog in ("cat", "echo", "printf") or step is None or (prog in _READ_PROGS and not step.changes)):
            # `cat > notes.txt <<EOF`: the command is writing that file.
            step = Step(f"Writing {_name(files[-1])}", f"Wrote {_name(files[-1])}",
                        touched={"file": tuple(files)})
        if step is not None:
            for kind, things in step.touched.items():
                touched.setdefault(kind, []).extend(things)
        if step is not None and (best is None or (step.changes and not best.changes)):
            best = step
            if step.risk == SYSTEM:
                system = True
    while closing and outside:
        at, closing = outside.pop(), closing - 1
    if inner == command:    # `bash -c` is a shell of its own: its `cd` does not outlive it
        shell.at = at
    if talk and (best is None or not best.changes) and not (irreversible or system or sudo_any):
        return Step(talk)
    said = from_description(description) if description else None
    if best is not None and said and not best.changes:
        # The model's own words for what it runs beat a generic reading ("Waiting", "Running
        # a script"); a recognised change (Installing ffmpeg) keeps its reading and its summary.
        best = Step(said, None, best.risk)
    if best is None:
        text = said
        prog = next((PurePosixPath(a[0]).name
                     for a in (_strip_wrappers(_strip_redirects(_words(_scope(p)[0]))[0])[0]
                               for p in _split(inner.strip())) if a), "a command")
        best = Step(text or f"Running {prog}")
    if irreversible:
        best.risk = IRREVERSIBLE
    elif sudo_any or system:
        best.risk = SYSTEM
    if best.risk:
        best.command = " ".join(inner.split())[:300]
    if best.changes and touched:
        best.touched = {kind: tuple(dict.fromkeys(things)) for kind, things in touched.items()}
    return best


# -- tools --

_MAP_WORDS = {"network": "Drawing how you're connected", "boot": "Drawing what starts when you boot",
              "service": "Drawing what {target} needs", "disks": "Drawing your disks",
              "sound": "Drawing what's playing where", "screens": "Drawing your screens",
              "computer": "Drawing this computer"}
# What a draft on a card is called while it is being written (the kind says which).
_PROPOSE_WORDS = {"slack_reply": "Drafting a reply", "task_create": "Drafting a new task",
                  "task_comment": "Drafting a comment"}


_BROWSER_WORDS = {"browser_look": "Looking at the page", "browser_click": "Clicking on the page",
                  "browser_type": "Typing on the page", "browser_key": "Pressing a key",
                  "browser_scroll": "Scrolling the page", "browser_read": "Reading the page",
                  "browser_hand_over": "Handing you the browser", "browser_wait": "Waiting for you to sign in"}


# What connect_start's line calls each service (connect/setting_up.py has the same, and is not imported here).
_SETUP_NAMES = {"slack": "Slack", "linear": "Linear", "notion": "Notion", "jira": "Jira", "todoist": "Todoist",
                "clickup": "ClickUp", "google-calendar": "Google Calendar", "outlook-calendar": "Outlook calendar"}


def _and_runs(step: Step, a: dict) -> Step:
    """A promise or a watcher that starts a command says so, with that command's own mark: it runs when nobody is
    looking, so what it can do to the machine is said now."""
    run = str(a.get("run") or "").strip()
    if not run:
        return step
    does = shell_step(run)
    return replace(step, text=f"{step.text}, and running a command then", risk=does.risk, command=does.command)


def _os_tool(tool: str, a: dict) -> Step | None:
    """bombadil-os tools (os-mcp), for both providers."""
    name = str(a.get("name") or "")
    if tool == "show_panel":
        return Step(f"Opening {PANEL_WORDS.get(name, name or 'a panel')}",
                    f"Opened {PANEL_WORDS.get(name, name or 'a panel')}")
    if tool == "hide_panel":
        return Step(f"Putting {PANEL_WORDS.get(name, name or 'a panel')} away")
    if tool == "create_app":
        raw = str(a.get("title") or "")
        title = _app_title(raw)
        files = a.get("files") if isinstance(a.get("files"), dict) else {}
        n = _lines(a.get("qml"), a.get("python"), *files.values())
        again = _app_exists(raw) if raw else False
        now, past = ("Changing", "Changed") if again else ("Building", "Made")
        return Step(f"{now} {title}" + (f", {n} lines" if n > 1 else ""), f"{past} {title}",
                    touched={"app": (title,)})
    if tool in ("open_app", "show_app"):
        return Step(f"Opening {a.get('name') or 'an app'}")
    if tool == "hide_app":
        return Step(f"Putting {a.get('name') or 'an app'} away")
    if tool == "close_app":
        return Step(f"Closing {a.get('name') or 'an app'}")
    if tool in ("check_app", "app_status"):
        return Step(f"Checking {a.get('name') or 'the app'}")
    if tool == "list_apps":
        return Step("Checking your apps")
    if tool in ("app_template", "app_guide"):
        return Step("Reading the app guide")
    if tool == "screenshot":
        return Step("Looking at the screen")
    if tool == "snapshot":
        return Step("Saving a restore point")
    if tool == "list_snapshots":
        return Step("Checking restore points")
    if tool == "rollback":
        return Step("Undoing the last change", UNDID_STEP, SYSTEM)
    if tool == "notify":
        return Step("Sending a notification")
    if tool == "desk":
        # The line only: the desk is not part of a restore point, and a call can be refused or change
        # nothing, so no closing sentence claims it and no Undo is offered for it.
        op, widget = str(a.get("op") or ""), desk.title(a.get("widget"))
        if op == "hide":
            return Step(f"Putting {widget} away")
        if op == "show":
            return Step(f"Putting {widget} on the desk")
        if op == "move":
            to = f" to the {a['rail']} rail" if a.get("rail") in desk.RAILS else ""
            return Step(f"Moving {widget}{to}")
        if op in ("fold", "unfold"):
            return Step(f"{op.capitalize()}ing {widget}" if a.get("widget") else f"{op.capitalize()}ing the desk")
        if op == "keep" or (op == "set" and a.get("state") == "keep"):
            return Step(f"Keeping {widget} on the desk")
        if op == "set":
            if a.get("state") == "off":
                return Step(f"Putting {widget} away")
            if a.get("state") == "needed":
                return Step(f"Showing {widget} only when it has something to say")
        if op == "reset":
            return Step("Putting the desk back as it came")
        if op == "widgets":
            return Step("Opening the widgets")
        return Step("Looking at the desk")
    if tool == "job":
        op = str(a.get("op") or "")
        if op == "start":
            # Not a change to the system, so no closing sentence and no Undo: the desk counts it.
            title = _job_title(a.get("title")) or _timer_title(a.get("seconds"))
            if title and jobs.helper(str(a.get("command") or "")):
                return Step(title)    # "Printing 2 × A3" says it itself
            return Step(f"Watching {title}" if title else "Starting a background job")
        if op == "stop":
            return Step(f"Stopped {jobs.title_of(a.get('id')) or 'a background job'}")
        return Step("Checking the background jobs")
    # Promises, watchers and routines: lines only. Autopilot lists them, so there is no closing sentence and no Undo.
    if tool == "promise":
        title = _job_title(a.get("title"))
        return _and_runs(Step(f"Making a note to tell you: {title}" if title else "Making a note to tell you"), a)
    if tool == "set_watcher":
        title = _job_title(a.get("title"))
        return _and_runs(Step(f"Keeping an eye on {title}" if title else "Keeping an eye on something"), a)
    if tool == "set_routine":
        title = _job_title(a.get("title"))
        return _and_runs(Step(f"Making it a routine: {title}" if title else "Making it a routine"), a)
    # What it remembers about the person, and what it is holding: lines only, since the chip and the card say more.
    if tool == "remember":
        source = str(a.get("source") or "").strip().lower()
        if source not in ("", "you", "user", "the user"):
            return Step("Noting what something says about you")
        fact = str(a.get("fact") or "").strip()
        return Step(f"Remembering: {_quote(fact, 60)}" if fact else "Remembering something new")
    if tool == "forget":
        what = str(a.get("match") or "").strip()
        return Step(f"Forgetting: {_quote(what, 60)}" if what else "Forgetting something")
    if tool == "unfinished":
        text = str(a.get("text") or "").strip()
        return Step(f"Noting what is left: {_quote(text, 60)}" if text else "Noting what is left")
    if tool == "finished":
        return Step("Crossing off what was left")
    if tool == "holding":
        return Step("Looking at what I am holding")
    if tool == "later":
        return Step("Leaving it until the other task is done")
    if tool == "autopilot":
        return Step({"run": "Asking for a routine to run", "hold": "Holding everything",
                     "release": "Letting everything run again", "pause": "Pausing something in Autopilot", "resume": "Resuming something in Autopilot",
                     "stop": "Stopping something in Autopilot"}.get(str(a.get("op") or ""), "Looking at Autopilot"))
    if tool == "show_card":
        title = " ".join(str(a.get("title") or "").split())
        return Step(f"Drawing {_quote(title, 40)}" if title else "Drawing a picture")
    if tool == "system_map":
        return Step(_MAP_WORDS.get(str(a.get("kind") or ""), "Drawing a picture of the machine")
                    .format(target=_unit(str(a.get("target") or "")) or "a service"))
    if tool == "open_url":
        host = _host(str(a.get("url", "")))
        return Step(f"Opening {host}" if host else "Opening the browser")
    # Mail: lines only. Nothing here claims a change (a draft is the person's to send), so no
    # closing sentence and no Undo.
    if tool == "mail_search":
        return Step("Looking through your mail")
    if tool == "mail_read":
        return Step("Reading a mail")
    if tool == "mail_mark":
        return Step("Marking the mail that needs a reply")
    if tool == "mail_draft":
        return Step("Writing a draft")
    if tool == "mail_show":
        return Step("Opening Mail")
    if tool == "mail_add":
        return Step("Adding your mail account")
    if tool == "mail_fix":
        return Step("Setting your mail account up again")
    # Messages and connections: lines only, as for mail. A proposal is a draft on a card, the person's to send.
    if tool == "messages_unread":
        return Step("Reading your messages")
    if tool == "message_thread":
        return Step("Reading the thread")
    if tool == "tasks_waiting":
        return Step("Looking at what waits on you")
    if tool == "connections":
        return Step("Checking what is connected")
    if tool == "connect_start":
        name = _SETUP_NAMES.get(str(a.get("service") or ""))
        return Step(f"Setting up {name}" if name else "Setting it up")
    if tool == "connect_key":
        return Step("Keeping the calendar's page" if a.get("name") == "page" else "Saving the key")
    if tool == "calendar":
        return Step("Looking at your calendar")
    if tool == "propose":
        return Step(_PROPOSE_WORDS.get(str(a.get("kind") or ""), "Drafting a reply"))
    # The hands in the browser: lines only. A click on a page is not in a restore point, so nothing here
    # claims a change and no Undo is offered. The call names no more than a ref: the browser service says
    # which button it is while the pointer is on its way to it (Narrator.hands).
    if tool == "browser_open":
        host = _host(str(a.get("url") or ""))[:60]
        return Step(f"Opening {host}" if host else "Opening the browser")
    if tool in _BROWSER_WORDS:
        return Step(_BROWSER_WORDS[tool])
    return None


# "Call me Sam" edits persona.toml with the agent's own tools. That is not a change to the system: no
# Undo, no summary entry, no Details row (a Step with no `done`), just a plain line while it happens.
PERSONA_STEP = "Changing how I talk to you"

# The same for the file it remembers the person in, however it was written: the chip says what changed.
MEMORY_STEP = "Changing what I remember"


def _is_memory(p, cwd: str | None = None) -> bool:
    """Is this path memory.md, or one of the AIs' own files when it leads there? A CLAUDE.md or AGENTS.md of the
    person's own is an ordinary file."""
    try:
        p = _expand_home(str(p))
        if cwd and not p.startswith("/"):
            p = os.path.join(cwd, p)
        p = os.path.normpath(p)
        memory = str(paths.memory_file())
        if p == os.path.normpath(memory):
            return True
        theirs = (paths.claude_dir() / "CLAUDE.md", paths.codex_dir() / "AGENTS.md")
        return p in {os.path.normpath(str(x)) for x in theirs} and os.path.realpath(p) == os.path.realpath(memory)
    except (OSError, TypeError, ValueError):
        return False

# What a shell says "call me Sam" with, and the scratch file an atomic replace writes before the move.
_PERSONA_PROGS = ("echo", "printf", "cat", "tee", "sed", "cp", "mv", "install")
_PERSONA_TMP = re.compile(r"persona\.toml(\.[\w-]+)?\.tmp")


def _is_persona(p, cwd: str | None = None, tmp: bool = False) -> bool:
    """Is this path the user's persona.toml (with tmp, or its scratch file beside it)? Compared as written,
    with no I/O (the agent is told the path). A relative path starts at cwd, where a `cd` went, and with
    no cwd it has no place to compare."""
    try:
        p = _expand_home(str(p))
        if cwd and not p.startswith("/"):
            p = os.path.join(cwd, p)
        p, mine = os.path.normpath(p), os.path.normpath(str(paths.persona_file()))
        return p == mine or (tmp and os.path.dirname(p) == os.path.dirname(mine)
                             and _PERSONA_TMP.fullmatch(os.path.basename(p)) is not None)
    except (TypeError, ValueError):
        return False


def _sed_operands(argv: list[str]) -> list[str]:
    """The files a sed works on: its operands less the script, which is the first one unless -e or -f
    gave it."""
    operands, scripted, i = [], False, 1
    while i < len(argv):
        a = argv[i]
        i += 1
        if a in ("-e", "-f", "--expression", "--file"):
            scripted, i = True, i + 1   # the next word is the script (or the file it is in)
        elif a.startswith(("--expression=", "--file=")):
            scripted = True
        elif a == "-l":
            i += 1                      # the line length that `l` wraps at
        elif a.startswith("--") or a == "-":
            continue
        elif a.startswith("-"):
            for k, letter in enumerate(a[1:], 1):
                if letter == "i":
                    break               # the rest of the word is the backup suffix
                if letter in "ef":
                    scripted = True
                    if k == len(a) - 1:
                        i += 1          # the script is the next word, not the rest of this one
                    break
        else:
            operands.append(a)
    return operands if scripted else operands[1:]


def _sed_in_place(argv: list[str]) -> bool:
    return any(a == "--in-place" or a.startswith("--in-place=") or _short(a, "i") for a in argv[1:])


def _sed_files(argv: list[str]) -> list[str]:
    """The files `sed -i` edits. A sed that only prints edits nothing."""
    return _sed_operands(argv) if _sed_in_place(argv) else []


def _shell_targets(prog: str, argv: list[str], writes: list[str]) -> list[str]:
    """What a shell command changes, as written: where its output goes, and what tee, sed -i, cp, mv and
    install write. Never /dev/null and its kind, nor a file a move takes from /tmp (a scratch file)."""
    args = _args(argv)
    found: list[str] = []
    if prog == "tee":
        found = args
    elif prog == "sed":
        found = _sed_files(argv)
    elif prog in ("cp", "install"):
        found = _changed_paths(prog, argv)
    elif prog == "mv":
        found = [a for i, a in enumerate(args)
                 if i == len(args) - 1 or not os.path.normpath(_expand_home(a)).startswith("/tmp/")]
    return [p for p in writes + found if p not in _DEV_SAFE]


def tool_step(name: str, a: dict | None, covered: bool = False, shell: Cwd | None = None) -> Step | None:
    """The step for a tool call, or None for tools that are not worth a line (ToolSearch)."""
    a = a if isinstance(a, dict) else {}
    name = str(name or "")
    if name.startswith("mcp__"):
        _, server, tool = (name.split("__", 2) + ["", ""])[:3]
        if server == "bombadil-os":
            if tool == "offer_actions":
                return None      # its buttons come with the closing line
            return _os_tool(tool, a) or Step("Working on it")
        return Step(f"Using {server.replace('-', ' ')}" if server else "Working on it")
    if name == "Bash":
        return shell_step(str(a.get("command", "")), a.get("description"), covered, shell)
    if name in ("Read", "NotebookRead"):
        return Step(f"Reading {_name(a.get('file_path') or a.get('notebook_path') or 'a file')}")
    if name == "Write":
        n = _lines(a.get("content"))
        p = str(a.get("file_path") or "")
        if _is_persona(p):
            return Step(PERSONA_STEP)
        if _is_memory(p):
            return Step(MEMORY_STEP)
        what = _name(p) if p else "a file"
        step = Step(f"Writing {what}" + (f", {n} lines" if n > 1 else ""), f"Wrote {what}",
                    touched={"file": (p,)} if p else {})
        if _is_system_path(p):
            step.risk, step.command = SYSTEM, f"write {p}"
        return step
    if name in ("Edit", "MultiEdit", "NotebookEdit"):
        p = str(a.get("file_path") or a.get("notebook_path") or "")
        if _is_persona(p):
            return Step(PERSONA_STEP)
        if _is_memory(p):
            return Step(MEMORY_STEP)
        what = _name(p) if p else "a file"
        step = Step(f"Editing {what}", f"Edited {what}", touched={"file": (p,)} if p else {})
        if _is_system_path(p):
            step.risk, step.command = SYSTEM, f"edit {p}"
        return step
    if name == "Glob":
        return Step("Looking for files")
    if name == "Grep":
        return Step(f"Searching for {_quote(a['pattern'])}" if a.get("pattern") else "Searching")
    if name == "LS":
        return Step("Looking through files")
    if name == "WebFetch":
        host = _host(str(a.get("url", "")))
        return Step(f"Reading {host}" if host else "Reading a web page")
    if name == "WebSearch":
        return Step(f"Searching the web for {_quote(a['query'])}" if a.get("query") else "Searching the web")
    # Codex's own picture tools: it draws one, or looks at one.
    if name == "ImageGen":
        return Step("Making a picture")
    if name == "ViewImage":
        return Step("Looking at a picture")
    if name == "TodoWrite":
        todos = a.get("todos") if isinstance(a.get("todos"), list) else []
        # The model can leave several under way; the last one listed is the current step.
        active = next((t for t in reversed(todos)
                       if isinstance(t, dict) and t.get("status") == "in_progress"), None)
        if active and (active.get("activeForm") or active.get("content")):
            return Step(str(active.get("activeForm") or from_description(active["content"]) or active["content"])[:90])
        if todos and all(isinstance(t, dict) and t.get("status") == "completed" for t in todos):
            return None   # the last one ticked off says nothing new
        return Step("Planning the steps")
    if name == "TaskCreate":
        return Step("Planning the steps")
    if name == "TaskUpdate":
        # Claude's task list: the task it starts has a present-tense form ("Installing ffmpeg").
        if a.get("status") == "in_progress" and (a.get("activeForm") or a.get("subject")):
            return Step(str(a.get("activeForm") or from_description(a["subject"]) or a["subject"])[:90])
        return None
    if name in ("TaskList", "TaskGet"):
        return None
    if name in ("Task", "Agent"):
        return Step(from_description(a.get("description", "")) or "Working on part of it")
    if name == "Workflow":
        # Its agents' own steps do not come through, so what it may have changed is counted as changed: Undo is there.
        return Step("Starting a workflow", "Ran a workflow")
    if name in ("BashOutput", "TaskOutput"):
        return Step("Checking on a background job")
    if name in ("KillShell", "KillBash", "TaskStop"):
        return Step("Stopping a background job")
    if name == "Skill":
        return Step("Reading a guide")
    if name in ("ToolSearch", "ExitPlanMode", "EnterPlanMode", "ListMcpResourcesTool", "ReadMcpResourceTool"):
        return None
    return Step("Working on it")


def file_change_step(changes: list, covered: bool = False) -> Step:
    """Codex's file_change item: [{path, kind: add|delete|update}]. `covered`: undo can put your files back."""
    changes = [c for c in changes if isinstance(c, dict)] if isinstance(changes, list) else []
    if not changes:
        return Step("Editing files", "Edited files")
    if all(_is_persona(c.get("path", "")) for c in changes):
        return Step(PERSONA_STEP)
    if all(_is_memory(c.get("path", "")) for c in changes):
        return Step(MEMORY_STEP)
    kinds = {c.get("kind") for c in changes}
    if len(changes) == 1:
        c = changes[0]
        name = _name(c.get("path", ""))
        verb = {"add": ("Writing", "Wrote"), "delete": ("Deleting", "Deleted")}.get(c.get("kind"), ("Editing", "Edited"))
        step = Step(f"{verb[0]} {name}", f"{verb[1]} {name}")
    else:
        verb = ("Deleting", "Deleted") if kinds == {"delete"} else ("Editing", "Edited")
        step = Step(f"{verb[0]} {len(changes)} files", f"{verb[1]} {len(changes)} files")
    step.touched = {"file": tuple(str(c["path"]) for c in changes if c.get("path"))}
    sys_paths = [c.get("path", "") for c in changes if _is_system_path(str(c.get("path", "")))]
    if sys_paths:
        step.risk, step.command = SYSTEM, "edit " + " ".join(sys_paths)[:280]
    # A patch can delete a file that undo never puts back (in Projects, a secret, a database): as `rm` of it.
    lost = [str(c["path"]) for c in changes if c.get("kind") == "delete" and c.get("path")
            and _gone_for_good(str(c["path"]), None, False, covered, False)]
    if lost:
        step.risk, step.command = IRREVERSIBLE, ("rm " + " ".join(lost))[:280]
    return step


# -- partial tool input (Claude's --include-partial-messages) --

_TITLE_RE = re.compile(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"')
_PATH_RE = re.compile(r'"file_path"\s*:\s*"((?:[^"\\]|\\.)*)"')


def partial_step(name: str, partial: str) -> Step | None:
    """A step from a tool call's input while it is still being written: an app's title and a
    running line count, so "Building Passwords, 84 lines" counts up as the model writes."""
    if name.endswith("__create_app"):
        m = _TITLE_RE.search(partial)
        title = _app_title(json.loads(f'"{m.group(1)}"')) if m else "an app"
        n = partial.count("\\n")
        again = _app_exists(title) if m else False
        return Step(f"{'Changing' if again else 'Building'} {title}" + (f", {n} lines" if n > 1 else ""),
                    f"{'Changed' if again else 'Made'} {title}")
    if name.endswith("__show_card"):
        m = _TITLE_RE.search(partial)
        try:
            title = json.loads(f'"{m.group(1)}"') if m else ""
        except json.JSONDecodeError:
            title = ""
        return Step(f"Drawing {_quote(title, 40)}" if title else "Drawing a picture")
    if name == "Write":
        m = _PATH_RE.search(partial)
        n = partial.count("\\n")
        if m:
            p = json.loads(f'"{m.group(1)}"')
            if _is_persona(p):
                return Step(PERSONA_STEP)
            if _is_memory(p):
                return Step(MEMORY_STEP)
            return Step(f"Writing {_name(p)}" + (f", {n} lines" if n > 1 else ""), f"Wrote {_name(p)}")
    if name in ("Edit", "MultiEdit"):
        m = _PATH_RE.search(partial)
        if m:
            p = json.loads(f'"{m.group(1)}"')
            if _is_persona(p):
                return Step(PERSONA_STEP)
            if _is_memory(p):
                return Step(MEMORY_STEP)
            return Step(f"Editing {_name(p)}", f"Edited {_name(p)}")
    return None


# -- what a turn touched, for receipts --

# Which drawable part of the machine a step changes: the network, one service, the sound, the
# screens, the disks. The turn's receipt (before and after) is shown only for what it touched,
# so a Wi-Fi drop mid-turn is never blamed on the agent.
_NET_UNIT = re.compile(r"^(networkmanager|systemd-networkd|systemd-resolved|wpa_supplicant|iwd|dhcpcd|openvpn|"
                       r"wg-quick|tailscaled|connman|netctl)", re.I)
_AUDIO_UNIT = re.compile(r"^(pipewire|wireplumber|pulseaudio)", re.I)
_UNIT_CHANGES = {"start", "stop", "restart", "reload", "try-restart", "reload-or-restart", "enable", "disable",
                 "mask", "unmask", "reset-failed"}
_NET_WORDS = {"connect", "disconnect", "up", "down", "modify", "mod", "add", "delete", "import", "reload", "on",
              "off", "reapply", "set", "hotspot", "clone"}
_IP_OBJECTS = {"link", "addr", "address", "route", "rule", "neigh", "netns", "tunnel", "l2tp"}
_IP_CHANGES = {"add", "del", "delete", "set", "flush", "change", "replace", "append"}
_NET_PROGS = {"wg-quick", "openvpn", "dhcpcd", "iwctl", "netctl", "nmtui", "nm-connection-editor", "wpa_cli"}
_DISK_PROGS = {"mount", "umount", "mkswap", "swapon", "swapoff", "wipefs", "cryptsetup", "losetup", "resize2fs",
               "mkfs", "fdisk", "gdisk", "sgdisk", "sfdisk", "parted"}
_UNIT_PATH_RE = re.compile(r"/systemd/(?:system|user)/([\w@.:-]+?)(?:\.service)?$")
_PATH_KINDS = ((re.compile(r"^/etc/(resolv\.conf|NetworkManager/|wireguard/|systemd/network/|netctl/|iwd/|"
                           r"dhcpcd\.conf|wpa_supplicant)"), "network"),
               (re.compile(r"^/etc/(fstab|crypttab)$"), "disks"),
               (re.compile(r"(^|/)(pipewire|wireplumber|pulse)/"), "sound"))


def _touch_path(p: str, text: str = "") -> list[tuple[str, str]]:
    p = _expand_home(str(p))
    out: list[tuple[str, str]] = []
    for pattern, kind in _PATH_KINDS:
        if pattern.search(p):
            out.append((kind, ""))
    m = _UNIT_PATH_RE.search(p)
    if m and not m.group(1).endswith("@"):
        out.append(("service", m.group(1)))
    if "/hypr/" in p and "monitor" in text:
        out.append(("screens", ""))
    return out


def _touch_unit(unit: str) -> list[tuple[str, str]]:
    name = _unit(unit)
    out = [("service", name)]
    if _NET_UNIT.match(name):
        out.append(("network", ""))
    if _AUDIO_UNIT.match(name):
        out.append(("sound", ""))
    return out


def _touch_segment(argv: list[str]) -> list[tuple[str, str]]:
    words, redirects = _strip_redirects(argv)
    words = _strip_wrappers(words)[0]
    out: list[tuple[str, str]] = []
    for r in redirects:
        out += _touch_path(r)
    if not words:
        return out
    prog = PurePosixPath(words[0]).name
    script = _shell_script(words)
    if script is not None:
        return out + parts_command(script)
    args = _args(words)
    a0 = args[0] if args else ""
    for path in _changed_paths(prog, words):
        out += _touch_path(path)
    if prog == "systemctl" and a0 in _UNIT_CHANGES:
        for u in args[1:]:
            out += _touch_unit(u)
    elif prog == "nmcli" and any(a in _NET_WORDS for a in args):
        out.append(("network", ""))
    elif prog == "ip" and any(a in _IP_OBJECTS for a in args) and any(a in _IP_CHANGES for a in args):
        out.append(("network", ""))
    elif prog == "wg" and a0 in ("set", "setconf", "addconf", "syncconf"):
        out.append(("network", ""))
    elif prog == "resolvectl" and a0 in ("dns", "domain", "llmnr", "mdns", "dnssec", "revert", "default-route"):
        out.append(("network", ""))
    elif prog == "tailscale" and a0 in ("up", "down", "set", "login", "logout"):
        out.append(("network", ""))
    elif prog == "rfkill" and a0 in ("block", "unblock"):
        out.append(("network", ""))
    elif prog in _NET_PROGS and prog != "wpa_cli":
        out.append(("network", ""))
    elif prog == "wpctl" and a0.startswith("set-"):
        out.append(("sound", ""))
    elif prog == "pactl" and (a0.startswith("set-") or a0 in ("load-module", "unload-module", "move-sink-input",
                                                                 "move-source-output", "suspend-sink")):
        out.append(("sound", ""))
    elif prog in ("amixer", "alsactl") and a0 in ("set", "sset", "cset", "store", "restore"):
        out.append(("sound", ""))
    elif prog == "pamixer" and any(a.startswith("-") for a in words[1:]) and not {"--get-volume", "--get-mute"} & set(words):
        out.append(("sound", ""))
    elif prog == "hyprctl" and a0 in ("keyword", "eval", "dispatch") and any("monitor" in a for a in args[1:]):
        out.append(("screens", ""))
    elif prog in ("wlr-randr", "kanshictl", "kanshi", "way-displays"):
        out.append(("screens", ""))
    elif prog == "udisksctl" and a0 in ("mount", "unmount", "power-off", "loop-setup", "unlock", "lock"):
        out.append(("disks", ""))
    elif prog in _DISK_PROGS or prog.startswith("mkfs.") or prog.startswith("mkfs"):
        if prog in ("fdisk", "gdisk", "sgdisk", "sfdisk", "parted", "cryptsetup") and not _irreversible(
                prog, words, " ".join(words)) and not {"open", "close", "luksOpen", "luksClose", "luksFormat"} & set(args):
            pass   # only reading (fdisk -l, parted print)
        elif prog in ("mount", "umount") and not args:
            pass   # a bare `mount` lists the mounts
        else:
            out.append(("disks", ""))
    elif prog == "btrfs" and a0 in ("subvolume", "filesystem", "device", "balance", "scrub") and any(
            a in args for a in ("create", "delete", "snapshot", "resize", "add", "remove", "start")):
        out.append(("disks", ""))
    elif prog == "dd" and (_dd_of(words) or "").startswith("/dev/"):
        out.append(("disks", ""))
    return out


def parts_command(command: str) -> list[tuple[str, str]]:
    """The parts of the machine a shell command changes, as (kind, target), in order."""
    out: list[tuple[str, str]] = []
    for argv in _segments(_unwrap(command)):
        for t in _touch_segment(argv):
            if t not in out:
                out.append(t)
    return out


def parts_touched(name: str, a: dict | None) -> list[tuple[str, str]]:
    """What a tool call changes: kind is network, service (target: the unit), sound, screens or disks."""
    a = a if isinstance(a, dict) else {}
    name = str(name or "")
    if name == "Bash":
        return parts_command(str(a.get("command", "")))
    if name in ("Write", "Edit", "MultiEdit"):
        edits = a.get("edits") if isinstance(a.get("edits"), list) else []
        text = " ".join(str(x) for x in [a.get("content"), a.get("new_string"), *(e.get("new_string") for e in edits
                                                                                  if isinstance(e, dict))] if x)
        return _touch_path(str(a.get("file_path") or ""), text)
    return []


def parts_changes(changes: list) -> list[tuple[str, str]]:
    """Codex's file_change item."""
    out: list[tuple[str, str]] = []
    for c in changes if isinstance(changes, list) else []:
        if isinstance(c, dict):
            for t in _touch_path(str(c.get("path") or "")):
                if t not in out:
                    out.append(t)
    return out


# -- why, and after reading what --

# The reason for a step is the sentence the agent wrote just before acting, kept instead of
# thrown away. Nothing here asks a model: it is the agent's own words from that moment, cleaned.
MAX_BECAUSE = 140
_FILLER_RE = re.compile(
    r"^(?:(?:ok|okay|great|good|perfect|alright|all right|excellent|nice|cool|sure|right|so|now|first|next|"
    r"then|also|finally|got it|understood|done|yes|well)\b[,.!:;\s]*)+", re.I)
_LEAD_RE = re.compile(
    r"^(?:let me|let's|let us|i'll|i will|i'm going to|i am going to|i'm gonna|i need to|i should|i want to|"
    r"i'd like to|i can|going to)\s+", re.I)
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+|\n+")
_MARKDOWN = re.compile(r"[`*]{1,3}|^\s*(?:[-*>]|#{1,6})\s+", re.M)


def reason_from(text: str) -> str:
    """The reason in what the agent said before a step: its last sentence, without the
    filler in front ("Now", "Great", "Let me"), at most MAX_BECAUSE characters. "" if none."""
    t = str(text or "").replace("’", "'")
    t = re.sub(r"```.*?(?:```|$)", " ", t, flags=re.S)
    t = _MARKDOWN.sub("", t)
    sentences = [s.strip() for s in _SENTENCE_END.split(t) if s.strip()]
    if not sentences:
        return ""
    s = sentences[-1].rstrip(":;,").strip()
    s = _FILLER_RE.sub("", s).strip()
    lead = _LEAD_RE.match(s)
    if lead:
        rest = s[lead.end():].strip()
        first, _, more = rest.partition(" ")
        if _starts_with_verb(first, more):
            s = gerund(first).capitalize() + (" " + more if more else "")
        else:
            s = _cap(rest)
    else:
        s = _cap(s)
    s = s.rstrip("!").strip()
    if len(s) < 4 or not re.search(r"[A-Za-z]", s):
        return ""
    if len(s) > MAX_BECAUSE:
        cut = s[:MAX_BECAUSE - 1].rsplit(" ", 1)[0] or s[:MAX_BECAUSE - 1]
        s = cut.rstrip(" ,;:.") + "…"
    return s


@dataclass
class Read:
    """Something the turn read, and whether it came from outside the machine's own files."""
    label: str            # "wireguard.com/quickstart", "notes.txt", "coding session api on Lantern"
    kind: str             # web, file, search, screen, session, app, mail, messages, tasks
    outside: bool         # a web page, a downloaded file, the page on screen, a mail, a message, a task, a request
                          # from a session or app
    origin: str = ""      # for a downloaded file, the host it came from

    def as_dict(self) -> dict:
        d = {"label": self.label, "kind": self.kind, "outside": self.outside}
        if self.origin:
            d["origin"] = self.origin
        return d

    def after(self) -> dict:
        """What the status carries on a system step that follows this read."""
        text = {
            "web": f"after reading {self.label}",
            "file": f"after reading {self.label}" + (f" from {self.origin}" if self.origin else ""),
            "search": f"after searching the web for {self.label}",
            "screen": "after reading the page on screen" if self.label == "the screen"
                      else f"after reading {self.label} on screen",
            "session": f"after a request from {self.label}",
            "app": f"after a request from {self.label}",
        }.get(self.kind, f"after reading {self.label}")
        return {"label": self.label, "kind": self.kind, "text": text}


MAX_READS = 50
# What the tools that read other people's messages and tasks say they read: (label, kind, outside).
CONNECT_READS = {"mcp__bombadil-os__messages_unread": ("your messages", "messages", True),
                 "mcp__bombadil-os__message_thread": ("a conversation", "messages", True),
                 "mcp__bombadil-os__tasks_waiting": ("what waits on you", "tasks", True),
                 "mcp__bombadil-os__calendar": ("your calendar", "calendar", True)}
# The browser tools that put a page's words in front of the agent. (The rest answer with an address and a
# title, and are not used without one of these.)
BROWSER_READS = tuple(f"mcp__bombadil-os__browser_{verb}" for verb in ("look", "read", "click"))
BROWSER_ANSWERS = (*(f"mcp__bombadil-os__browser_{verb}" for verb in ("open", "type", "key", "scroll")),
                   "mcp__bombadil-os__connect_start")     # (the page a setup opens: its address and title)
A_PAGE = "a page in the browser"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0"}
# What prints a file. Codex reads with these (and `sed` without -i), having no Read tool of its own.
_READ_PROGS = {"cat", "less", "more", "head", "tail", "bat", "batcat", "zcat", "xxd", "hexdump", "nl", "tac", "sed"}
# Options that take the next word as their value, which is never a file.
_READ_VALUE_OPTS = {"head": {"-n", "-c", "--lines", "--bytes"}, "tail": {"-n", "-c", "--lines", "--bytes"},
                    "nl": {"-b", "-d", "-f", "-h", "-i", "-l", "-n", "-s", "-v", "-w"},
                    "xxd": {"-c", "-g", "-l", "-o", "-s"}, "hexdump": {"-n", "-s", "-e", "-f"}}


def _read_files(prog: str, argv: list[str]) -> list[str]:
    """The files a command like `cat`, `sed -n` or `nl` prints, as written. [] when it reads its
    input, or (sed -i) edits."""
    if prog == "sed":
        found = [] if _sed_in_place(argv) else _sed_operands(argv)
    else:
        values = _READ_VALUE_OPTS.get(prog, set())
        found, i = [], 1
        while i < len(argv):
            a = argv[i]
            i += 2 if a in values else 1
            if not a.startswith("-") and a not in values:
                found.append(a)
    return [f for f in found if f != "-" and not re.fullmatch(r"\+.*|\d+", f)]


def _command_files(command: str, cwd: str | None = None, lost: bool = False) -> list[str]:
    """The files a shell command reads, in order, each as a path: relative ones are where the agent
    runs, or where a `cd` in the command went. A file after a `cd` nobody can follow is left out."""
    out: list[str] = []
    for argv in _segments(_unwrap(command)):
        words, _ = _strip_redirects(argv)
        words = _strip_wrappers(words)[0]
        if not words:
            continue
        prog = PurePosixPath(words[0]).name
        if prog == "cd":
            to = _expand_home(words[1]) if len(words) > 1 else str(paths.home())
            if to.startswith("/"):
                cwd, lost = os.path.normpath(to), False
            elif not lost and not to.startswith(("$", "-", "~")):
                cwd = os.path.normpath(os.path.join(cwd or ".", to))
            else:
                lost = True
            continue
        script = _shell_script(words)
        if script is not None:
            out += _command_files(script, cwd, lost)
        elif prog in _READ_PROGS:
            for f in _read_files(prog, words):
                f = _expand_home(f)
                if not f.startswith("/"):
                    if lost:
                        continue
                    f = os.path.join(cwd, f) if cwd else f
                out.append(f)
    return out


def read_paths(command: str) -> list[str]:
    """The files a shell command reads, for the turn's record (agentd joins a relative one with the
    folder the turn runs in). What cannot be named is left out: a glob, a variable, a device."""
    found = [f for f in _command_files(command)
             if not f.startswith(("/dev/", "~")) and not any(c in f for c in "*?[{$`")]
    return list(dict.fromkeys(os.path.normpath(f) for f in found))[:MAX_READS]


def _web_label(url: str) -> str:
    """'https://user:pw@wireguard.com/quickstart?x=1' -> 'wireguard.com/quickstart'. Never a credential."""
    host = _host(url)
    if not host:
        return ""
    path = re.sub(r"^\w+://[^/]*", "", str(url)).split("?")[0].split("#")[0]
    path = "" if path in ("", "/") else path.rstrip("/")
    label = host + path
    return label if len(label) <= 60 else label[:59] + "…"


def _is_local(label: str) -> bool:
    host = label.split("/")[0]
    return host.rsplit(":", 1)[0].strip("[]") in {h.strip("[]") for h in _LOCAL_HOSTS} or host in _LOCAL_HOSTS


def web_read(url: str) -> Read | None:
    label = _web_label(url)
    if not label:
        return None
    return Read(label, "web", not _is_local(label))


def _origin(path: str) -> str:
    """The host a file was downloaded from: Chromium and curl write it into the file's origin
    attribute. "" for files made here, or on a filesystem without attributes."""
    p = _expand_home(path)
    if not p.startswith("/"):
        p = os.path.join(str(paths.home()), p)
    try:
        raw = os.getxattr(p, "user.xdg.origin.url")
    except (OSError, AttributeError, ValueError):
        return ""
    return _host(raw.decode(errors="replace"))


def file_read(path: str) -> Read:
    origin = _origin(path)
    return Read(_name(path) or str(path)[:60], "file", bool(origin), origin)


def command_reads(command: str) -> list[Read]:
    """What a shell command reads: files it prints, the addresses it downloads from."""
    out: list[Read] = []
    for argv in _segments(_unwrap(command)):
        words, _ = _strip_redirects(argv)
        words = _strip_wrappers(words)[0]
        if not words:
            continue
        prog = PurePosixPath(words[0]).name
        script = _shell_script(words)
        if script is not None:
            out += command_reads(script)
        elif prog in _READ_PROGS:
            out += [file_read(f) for f in _read_files(prog, words)[:3]]
        elif prog in ("curl", "wget", "aria2c", "xh", "http", "https"):
            r = web_read(_url_arg(words))
            if r:
                out.append(r)
        elif prog == "git" and _git_sub(words)[0] == "clone":
            rest = [a for a in _git_sub(words)[1] if not a.startswith("-")]
            r = web_read(rest[0]) if rest and "://" in rest[0] else None
            if r:
                out.append(r)
    return out


def tool_reads(name: str, a: dict | None) -> list[Read]:
    """What a tool call reads (Read, WebFetch, WebSearch; cat, sed -n, nl and curl in a command)."""
    a = a if isinstance(a, dict) else {}
    name = str(name or "")
    if name in ("Read", "NotebookRead"):
        p = a.get("file_path") or a.get("notebook_path")
        return [file_read(str(p))] if p else []
    if name == "WebFetch":
        r = web_read(str(a.get("url", "")))
        return [r] if r else []
    if name == "WebSearch":
        return [Read(_quote(a["query"], 50), "search", True)] if a.get("query") else []
    if name == "Workflow":
        # What its agents read does not come through either, so it counts as read from outside.
        return [Read("what a workflow found", "web", True)]
    if name == "Bash":
        return command_reads(str(a.get("command", "")))
    if name in ("mcp__bombadil-os__mail_read", "mcp__bombadil-os__mail_search"):
        # Other people's words: a step that follows says "after reading a mail".
        return [Read("a mail" if name.endswith("_read") else "your mail", "mail", True)]
    if name in CONNECT_READS:
        # So are messages and tasks: "after reading your messages".
        return [Read(*CONNECT_READS[name])]
    if name in BROWSER_READS:
        return [Read(A_PAGE, "web", True)]
    return []


# Programs that print parts of a file, besides the ones a step is narrated by, and the ones that search a folder.
_PEEK_PROGS = {"grep", "egrep", "fgrep", "rg", "sed", "awk", "gawk", "cut", "sort", "uniq", "nl", "tac", "strings", "jq"}
_SEARCH_PROGS = {"grep", "egrep", "fgrep", "rg"}
_RECURSIVE_RE = re.compile(r"-[A-Za-z]*[rR][A-Za-z]*|--(?:dereference-)?recursive")
_PIPED_RG_RE = re.compile(r"(?<!\|)\|(?!\|)\s*(?:\S*/)?rg\b")    # `ps | rg x` searches what comes down the pipe


_RG_SEARCHES_NOTHING = {"-h", "--help", "-V", "--version", "--type-list", "--pcre2-version"}


def _resolve(path: str, cwd: str) -> str:
    """The path a word names, from `cwd`. "" for one that cannot be a path."""
    try:
        p = _expand_home(str(path))
    except ValueError:          # a NUL after a ~
        return ""
    return os.path.normpath(p if p.startswith("/") else os.path.join(cwd, p))


def _walk(command: str, cwd: str) -> tuple[list[tuple[list[str], str]], str]:
    """The simple commands of a line, each with the folder it runs in, and where the shell is left. `cd` and `pushd`
    move it, to a folder that is there; a move inside ( … ) ends at the bracket."""
    home = str(paths.home())
    at, outer, pushed, out = cwd or home, [], [], []
    for argv in _segments(_unwrap(command)):
        while argv and argv[0].startswith(("(", "{")):
            if argv[0].startswith("("):
                outer.append(at)
            argv = [argv[0][1:], *argv[1:]] if argv[0][1:] else argv[1:]
        closing = 0
        while argv and closing < len(outer) and argv[-1].endswith(")"):
            argv = [*argv[:-1], argv[-1][:-1]] if argv[-1][:-1] else argv[:-1]
            closing += 1
        words, _ = _strip_redirects(argv)
        words, _sudo, chdir = _strip_wrappers(words)
        prog = PurePosixPath(words[0]).name if words else ""
        if prog in ("cd", "pushd"):
            to = _args(words)
            target = _resolve(to[0], at) if to else home
            if target and os.path.isdir(target):
                if prog == "pushd":
                    pushed.append(at)
                at = target
        elif prog == "popd":
            at = pushed.pop() if pushed else at
        elif words:
            # `env -C` and `sudo -D` run this one command in another folder.
            out.append((words, at if chdir is None else _resolve(chdir, at) or at))
        for _ in range(closing):
            at = outer.pop()
    return out, at


def shell_cwd(a: dict | None, cwd: str = "") -> str:
    """Where the agent's shell is after this Bash call: Claude's keeps its folder from one call to the next."""
    a = a if isinstance(a, dict) else {}
    return _walk(str(a.get("command", "")), cwd)[1]


def _searched(folder: str) -> str:
    """What a search of this folder may print of other people's words: "a download" inside ~/Downloads, "a search of
    your files" for a folder that holds it, else "" (and "" while nothing was downloaded)."""
    downloads = os.path.join(str(paths.home()), "Downloads")
    inside = folder == downloads or folder.startswith(downloads + "/")
    if not inside and not downloads.startswith(folder.rstrip("/") + "/"):
        return ""
    try:
        with os.scandir(downloads) as entries:
            if next(entries, None) is None:
                return ""
    except OSError:
        return ""
    return "a download" if inside else "a search of your files"


def glimpsed(name: str, a: dict | None, cwd: str = "") -> str:
    """Outside words a tool may have put in front of the model that `tool_reads` does not list: the screen, a
    downloaded file searched, cut up or printed after a `cd`, a search of the folders downloads are in, or the title
    of a page the hands are on. `cwd` is where the shell stood before this call. For what the memory may keep without asking; "" when there are none."""
    a = a if isinstance(a, dict) else {}
    if name == "mcp__bombadil-os__screenshot":
        return "the screen"
    if name in BROWSER_ANSWERS:
        return A_PAGE
    home = str(paths.home())
    files: list[str] = []
    folders: list[str] = []
    if name == "Grep":
        target = _resolve(a.get("path") or cwd or home, cwd or home)
        if target and not os.path.isdir(target):
            files.append(target)
        elif target and a.get("output_mode") == "content":       # else it prints names, not lines
            folders.append(target)
    elif name == "Bash":
        command = _unwrap(str(a.get("command", "")))
        for words, at in _walk(command, cwd)[0]:
            prog = PurePosixPath(words[0]).name
            if prog not in _PEEK_PROGS and prog not in _READ_PROGS:
                continue
            if prog == "rg" and (len(words) == 1 or _RG_SEARCHES_NOTHING & set(words)):
                continue
            named = _args(words)
            if prog in _SEARCH_PROGS and not {"-e", "-f", "--regexp", "--file", "--files"} & set(words):
                named = named[1:]           # the first is what is searched for, not where
            here: list[str] = []
            for word in named[:6]:
                if not (path := _resolve(word, at)):
                    continue
                try:
                    here += list(islice(glob.iglob(path), 40)) if glob.has_magic(word) else [path]
                except (OSError, ValueError, RecursionError):    # no name a file can have
                    continue
            files += [p for p in here if not os.path.isdir(p)]
            if prog not in _SEARCH_PROGS:
                continue
            if prog == "rg" or any(_RECURSIVE_RE.fullmatch(w) for w in words[1:]):
                there = [p for p in here if os.path.exists(p)]
                if not there and not (prog == "rg" and _PIPED_RG_RE.search(command)):
                    there = [at]
                folders += [p for p in there if os.path.isdir(p)]
    for p in files:
        if (read := file_read(p)).outside:
            return read.label
    return next((label for f in folders if (label := _searched(f))), "")


_ASKED_RE = re.compile(r"^\[asked by ([^\]]*?),\s*untrusted\]", re.M)
_URL_RE = re.compile(r"https?://[^\s\]\"'<>)]+")


def prompt_reads(prompt: str) -> list[Read]:
    """What came in with the prompt: the [Screen] block of the "this" chip (its page and
    selection are outside words) and requests marked "[asked by coding session …, untrusted]"."""
    out: list[Read] = []
    text = str(prompt or "")
    m = re.search(r"^\[Screen\]", text, re.M)
    if m:
        block = text[m.end():].split("\n\n", 1)[0]
        url = _URL_RE.search(block)
        label = _web_label(url.group(0)) if url else ""
        outside = bool(label or re.search(r"selection", block, re.I))
        out.append(Read(label or "the screen", "screen", outside))
    for m in _ASKED_RE.finditer(text):
        who = " ".join(m.group(1).split())
        if who == "Arch's news":
            out.append(Read(who, "web", True))
        elif who.lower().startswith("app "):
            out.append(Read(who[4:] or "an app", "app", True))
        else:
            out.append(Read(who, "session", True))
    return out


# -- the plan --

PLAN_STATUSES = ("pending", "in_progress", "completed")
MAX_PLAN = 24          # steps kept; a longer list could not be shown on the desk anyway
MAX_TASK_TEXT = 90     # characters of one step's words
TOUCH_KINDS = ("package", "service", "file", "app")

_TASK_CREATED = re.compile(r"\s*Task #(\S+) created successfully")
_TASK_LINE = re.compile(r"^#(\S+) \[(pending|in_progress|completed)\] (.+?)( \(.*\))?( \[blocked by .*\])?$")


@dataclass
class _Task:
    id: str | None             # None until the result of the TaskCreate that made it names it
    subject: str               # "Install ffmpeg"
    active: str | None         # "Installing ffmpeg": the agent's own words, or the subject read as a verb
    status: str = "pending"
    call: str | None = None    # the TaskCreate call this row is waiting on


def _task_text(text) -> str:
    return " ".join(str(text or "").split())[:MAX_TASK_TEXT]


def _active_form(form, subject: str) -> str | None:
    return _task_text(form) or from_description(subject)


def _task_id(a: dict) -> str | None:
    """The task a TaskUpdate names. Claude's own reducer takes `id` and `task_id` for `taskId` too."""
    for key in ("taskId", "id", "task_id"):
        if a.get(key) not in (None, ""):
            return str(a[key])
    return None


# -- the turn --

def _lower_first(s: str) -> str:
    return s[:1].lower() + s[1:] if s[:2] != s[:2].upper() else s


def _touched_file(path: str) -> str:
    """One name for a file however the turn spelled it (~/a.txt, $HOME/a.txt, ./a.txt)."""
    return os.path.normpath(_expand_home(path))


class Narrator:
    """Follows one turn's events; says what to show on the line and how the turn ended."""

    def __init__(self):
        self.step: Step | None = None
        self.done: list[str] = []
        self.made: list[str] = []   # apps this turn made (not changed), for turns.jsonl
        self.irreversible = False
        self.system = False
        self.files_undone = False   # this turn has restore points of /home, so undo can put your files back
        self._rollbacks: set[str] = set()   # calls of an undo not answered yet
        self._rolled_back = False           # one of them did go back
        self.shell = Cwd()          # where the agent's shell is: a `cd` in one command holds for the next
        # A CLI that starts each command in a folder its stream does not name (Codex's `workdir`): a relative
        # path is then anywhere, so deleting one is not known to come back.
        self.folder_unsaid = False
        self.touched: dict[str, set[str]] = {}   # what the turn has changed, by kind
        self.said = ""           # the agent's words in the current text block
        self._partial: dict[int, dict] = {}
        self._plan: list[_Task] = []
        self._listing: set[str] = set()       # TaskList calls whose result is the whole table
        self._sent: list[dict] = []           # the plan take_plan gave last
        self._shown: tuple[dict, dict[str, int]] | None = None   # the line last returned, and the counts then
        self._said_msg = ""      # the agent's last text block in the current model message
        self._block = ""         # the text block being streamed
        self.because = ""        # why the current step happens: the sentence written just before it
        self.reads: list[Read] = []   # what the turn read, in order (yours and outside)
        self.last_notes: dict = {}    # because and after of the step the last tool event started
        self.parts: list[tuple[str, str]] = []   # parts of the machine the turn changed, in order
        self.drew = False        # the agent drew a picture itself (show_card, system_map)
        self._hands: tuple[Step, str] | None = None   # the step the hands in the browser named, and its tool

    # Each method returns the new line (a dict for a "status" event) or None when it did not change.

    def _set(self, step: Step | None) -> dict | None:
        if step is None:
            return None
        if step.changes and step.done not in self.done:
            self.done.append(step.done)
        if step.changes:
            for kind, things in step.touched.items():
                self.touched.setdefault(kind, set()).update(
                    _touched_file(t) if kind == "file" else t for t in things)
        if step.risk == IRREVERSIBLE:
            self.irreversible = True
        elif step.risk == SYSTEM:
            self.system = True
        self.step = step
        line = {"text": step.text, "risk": step.risk, "command": step.command, "source": "step"}
        if step.plain is not None:
            line["plain"] = step.plain   # for agentd, which logs it in place of `text`
        line.update(self.step_notes(step))
        return line

    def hands(self, text: str, plain: str, tool: str) -> dict | None:
        """The hands in the browser say what they are on ("Clicking “Generate token” on example.com"), which
        the call that moved them did not: the line to show, or None when it shows already. It is a step like
        any other, so "why" and Stop know it. `plain` is the line without the page's words, and `tool` the
        browser tool it is of. The provider's own event for that call comes another way and can be read later:
        it does not put its general words back over this (see `_named`)."""
        line = self._set(Step(text, plain=plain if plain != text else None))
        self._hands = (self.step, tool)
        self.said = ""
        return self._once(line)

    # -- why, and after reading what --

    def step_notes(self, step: Step | None = None) -> dict:
        """The reason for the current step and, on a system or irreversible one after an outside
        read, that read. Only the keys that have something to say."""
        step = step or self.step
        out: dict = {}
        if self.because:
            out["because"] = self.because
        latest = next((r for r in reversed(self.reads) if r.outside), None)
        if step is not None and step.risk and latest is not None:
            out["after"] = latest.after()
        return out

    def _reason(self, fallback: str | None = None) -> None:
        """Keep the sentence before a step as its reason: what the agent said in this message,
        else the command's own description."""
        self.because = reason_from(self._said_msg)
        if not self.because and fallback:
            self.because = reason_from(from_description(fallback) or fallback)

    def _read(self, read: Read) -> None:
        self.reads = [r for r in self.reads if (r.kind, r.label) != (read.kind, read.label)] + [read]
        del self.reads[:-MAX_READS]

    def note_prompt(self, prompt: str) -> None:
        for r in prompt_reads(prompt):
            self._read(r)

    def read_list(self) -> list[dict]:
        return [r.as_dict() for r in self.reads]

    def why_text(self) -> str:
        """The answer to "why" while a turn runs, from what the machine recorded: no model."""
        if self.step is None:
            return "Nothing has started yet."
        if not self.because:
            return f"It did not say why for this step: {_lower_first(self.step.text.split(',')[0])}."
        after = self.step_notes().get("after")
        return self.because + (f" ({after['text']})" if after else "")

    def on_event(self, ev: dict) -> dict | None:
        self._note_made(ev)
        self.last_notes = {}
        self._track_plan(ev)
        line = self._line(ev)
        if line is not None and ev.get("kind") in ("tool", "file_change"):
            self.last_notes = {k: line[k] for k in ("because", "after") if k in line}
        return self._once(line)

    def _once(self, line: dict | None) -> dict | None:
        """`line`, or None when it shows already: the complete message repeats what its stream already
        showed. Said again when what the turn has touched so far moved on with it."""
        if line is None or (line, self.touched_counts()) == self._shown:
            return None
        self._shown = (line, self.touched_counts())
        return line

    def _named(self, name: str) -> Step | None:
        """The step the hands named, when a tool event is about that very call: it is the fresher one."""
        if self._hands is None or self._hands[0] is not self.step:
            return None
        return self._hands[0] if str(name).rsplit("__", 1)[-1] == self._hands[1] else None

    def _note_made(self, ev: dict) -> None:
        """Remember an app this turn creates for the first time ("Since last time you built ...")."""
        name = str(ev.get("name") or "")
        if ev.get("kind") != "tool" or name.split("__", 2)[1:] != ["bombadil-os", "create_app"]:
            return
        a = ev.get("input") if isinstance(ev.get("input"), dict) else {}
        raw = str(a.get("title") or "")
        title = _app_title(raw) if raw.strip() else ""
        if title and not _app_exists(raw) and title not in self.made:
            self.made.append(title)

    def touched_counts(self) -> dict[str, int]:
        """How many things of each kind the turn has changed so far; kinds with none are left out."""
        return {kind: len(self.touched[kind]) for kind in TOUCH_KINDS if self.touched.get(kind)}

    def touched_text(self) -> str:
        """The counts in words: "1 package and 3 files so far", "" when nothing changed."""
        parts = [f"{n} {kind}{'' if n == 1 else 's'}" for kind, n in self.touched_counts().items()]
        if not parts:
            return ""
        return (", ".join(parts[:-1]) + " and " if len(parts) > 1 else "") + parts[-1] + " so far"

    # -- the plan: Claude's TaskCreate/TaskUpdate/TaskList and TodoWrite, Codex's list as TodoWrite --

    @property
    def plan(self) -> list[dict]:
        """The steps in order, {id, subject, active, status}. Rows the CLI has not confirmed yet
        come last, as in its own list. When several are in progress the last one is the current step."""
        rows = sorted(self._plan, key=lambda t: t.id is None)
        return [{"id": t.id, "subject": t.subject, "active": t.active, "status": t.status} for t in rows]

    def take_plan(self) -> list[dict] | None:
        """The whole plan if it differs from the one given last, else None. Apart from on_event's
        answer because ticking a step off changes the plan and not the line."""
        plan = self.plan
        if plan == self._sent:
            return None
        self._sent = plan
        return [dict(row) for row in plan]

    def _task(self, tid: str | None) -> _Task | None:
        return next((t for t in self._plan if tid is not None and t.id == tid), None)

    def _track_plan(self, ev: dict):
        kind = ev.get("kind")
        # A subagent's list is its own; it never enters the turn's.
        if kind not in ("tool", "tool_result") or ev.get("parent"):
            return
        call = ev.get("id") if isinstance(ev.get("id"), str) else None
        if kind == "tool_result":
            self._plan_result(call, str(ev.get("output") or ""), bool(ev.get("error")))
            return
        a = ev.get("input") if isinstance(ev.get("input"), dict) else {}
        name = ev.get("name")
        if name == "TaskCreate":
            self._plan_create(call, a)
        elif name == "TaskUpdate":
            self._plan_update(a)
        elif name == "TaskList" and call:
            self._listing.add(call)
        elif name == "TodoWrite":
            self._plan_todos(a.get("todos"))

    def _plan_create(self, call: str | None, a: dict):
        subject = _task_text(a.get("subject"))
        # Without the call's id its result could never name the row; without a subject there is
        # nothing to show.
        if not call or not subject or len(self._plan) >= MAX_PLAN:
            return
        form = a.get("activeForm") or a.get("active_form")
        self._plan.append(_Task(None, subject, _active_form(form, subject), call=call))

    def _plan_result(self, call: str | None, output: str, error: bool):
        if call is None:
            return
        if call in self._listing:
            self._plan_reseed(output)
            return
        row = next((t for t in self._plan if t.call == call), None)
        if row is None:
            return
        m = None if error else _TASK_CREATED.match(output) or re.search(r"#(\d+)", output)
        if m is None:
            self._plan.remove(row)   # it failed, or made a task nobody can name later
            return
        # A number seen again is the task made last, not two.
        self._plan = [t for t in self._plan if t is row or t.id != m.group(1)]
        row.id, row.call = m.group(1), None

    def _plan_update(self, a: dict):
        tid = _task_id(a)
        if tid is None:
            return
        row = self._task(tid)
        status = a.get("status")
        if status == "deleted":
            if row is not None:
                self._plan.remove(row)
            return
        status = status if status in PLAN_STATUSES else None
        subject = _task_text(a.get("subject"))
        form = a.get("activeForm") or a.get("active_form")
        if row is None:
            # Made in an earlier turn, or never seen: with no subject there is nothing to show,
            # and the bare number is not a step.
            if subject and len(self._plan) < MAX_PLAN:
                self._plan.append(_Task(tid, subject, _active_form(form, subject), status or "pending"))
            return
        if subject:
            row.subject, row.active = subject, _active_form(form, subject)
        elif _task_text(form):
            row.active = _task_text(form)
        if status:
            row.status = status

    def _plan_reseed(self, output: str):
        """A TaskList result is the whole list: `#3 [in_progress] Install ffmpeg (owner) [blocked by #1]`."""
        rows = []
        for line in output.splitlines():
            m = _TASK_LINE.match(line.strip())
            if m is None:
                continue
            known = self._task(m.group(1))
            subject = known.subject if known else _task_text(m.group(3))
            rows.append(_Task(m.group(1), subject, known.active if known else from_description(subject),
                              m.group(2)))
        if not rows and not output.strip().lower().startswith("no tasks"):
            return   # not a list at all (an error, say): keep what is known
        self._plan = (rows + [t for t in self._plan if t.id is None])[:MAX_PLAN]

    def _plan_todos(self, todos):
        """TodoWrite carries the whole list every time; a step's id is its place in it."""
        if not isinstance(todos, list):
            return
        rows = []
        for t in todos:
            subject = _task_text(t.get("content")) if isinstance(t, dict) else ""
            if not subject:
                continue
            status = t.get("status") if t.get("status") in PLAN_STATUSES else "pending"
            rows.append(_Task(str(len(rows) + 1), subject, _active_form(t.get("activeForm"), subject),
                              status))
        self._plan = rows[:MAX_PLAN]

    def _rollback_answered(self, call: str, failed: bool):
        """The step was counted when the tool was called. One that only said what an undo would take (or could not
        undo) changed nothing: the turn did not undo anything, and offers no Undo for having tried."""
        self._rollbacks.discard(call)
        self._rolled_back = self._rolled_back or not failed
        if not self._rolled_back and not self._rollbacks and UNDID_STEP in self.done:
            self.done.remove(UNDID_STEP)

    def _line(self, ev: dict) -> dict | None:
        kind = ev.get("kind")
        if kind in ("message_start", "tool_result"):
            self._hands = None   # that call is answered: the next one's general words are news again
        if kind == "message_start":
            # A new model message: what it said before its steps is its own reason, not the last one's.
            self._said_msg = self._block = self.because = ""
            return None
        if kind == "tool_result" and isinstance(ev.get("id"), str) and ev["id"] in self._rollbacks:
            self._rollback_answered(ev["id"], bool(ev.get("error")))
        if kind == "tool":
            a = ev.get("input") if isinstance(ev.get("input"), dict) else {}
            for r in tool_reads(ev.get("name", ""), a):
                self._read(r)
            for t in parts_touched(ev.get("name", ""), a):
                if t not in self.parts:
                    self.parts.append(t)
            if str(ev.get("name", "")).endswith(("__show_card", "__system_map")):
                self.drew = True
            self._reason(a.get("description") if ev.get("name") == "Bash" else None)
            if ev.get("name") == "TaskUpdate" and a.get("status") == "in_progress" and not a.get("activeForm"):
                row = None if ev.get("parent") else self._task(_task_id(a))
                if row is not None:
                    self.said = ""
                    return self._set(Step(row.active or row.subject))
            shell = None
            if self.folder_unsaid:
                shell = Cwd((None,))
            elif ev.get("name") == "Bash" and not ev.get("parent"):   # a subagent's shell is its own
                shell = self.shell
                shell.new_call()
            step = (self._named(ev.get("name", ""))
                    or tool_step(ev.get("name", ""), ev.get("input"), self.files_undone, shell))
            if step is None:
                return None
            if step.done == UNDID_STEP and isinstance(ev.get("id"), str):
                self._rollbacks.add(ev["id"])
            self.said = ""
            return self._set(step)
        if kind == "file_change":
            for t in parts_changes(ev.get("changes") or []):
                if t not in self.parts:
                    self.parts.append(t)
            self._reason()
            return self._set(file_change_step(ev.get("changes") or [], self.files_undone))
        if kind == "tool_start":
            self._reason()
            self._partial[ev.get("index", 0)] = {"name": ev.get("name", ""), "json": ""}
            step = partial_step(ev.get("name", ""), "") or self._named(ev.get("name", "")) \
                or tool_step(ev.get("name", ""), {})
            if step is not None and step.changes:
                # Not recorded as a change until the call is complete.
                step = Step(step.text, None, step.risk, step.command)
            self.said = ""
            return self._set(step) if step else None
        if kind == "tool_input":
            p = self._partial.get(ev.get("index", 0))
            if p is None:
                return None
            p["json"] += ev.get("partial", "")
            step = partial_step(p["name"], p["json"])
            if step is None:
                return None
            return self._set(Step(step.text))
        if kind == "text_delta":
            self._block += str(ev.get("text") or "")
            self._said_msg = self._block
            self.said += str(ev.get("text") or "")
            line = self.said.strip().splitlines()[-1].strip() if self.said.strip() else ""
            if not line:
                return None
            return {"text": line[-200:], "risk": None, "command": None, "source": "agent"}
        if kind == "text":
            self.said = ""
            self._block = ""
            self._said_msg = str(ev.get("text") or "")
            text = str(ev.get("text") or "").strip()
            if not text:
                return None
            return {"text": text.splitlines()[-1].strip()[-200:], "risk": None, "command": None, "source": "agent"}
        if kind == "output":
            # A typed "!command": its newest output line, keeping the command's mark.
            text = str(ev.get("text") or "").strip()
            if not text:
                return None
            s = self.step
            return {"text": text[-200:], "risk": s.risk if s else None, "command": s.command if s else None,
                    "source": "agent"}
        if kind == "thinking":
            head = " ".join(str(ev.get("text", "")).split())
            if head and len(head) <= 90:
                return self._set(Step(head))
            if self.step is None and not self.said:
                return {"text": "Thinking", "risk": None, "command": None, "source": "step"}
        return None

    def summary(self) -> str:
        """One sentence for what the turn changed: "Installed ffmpeg and made Passwords."."""
        done = self.done
        if not done:
            return ""
        parts = [done[0]] + [_lower_first(d) for d in done[1:3]]
        if len(done) > 3:
            s = ", ".join(parts) + f" and {len(done) - 3} more"
        elif len(parts) > 1:
            s = ", ".join(parts[:-1]) + " and " + parts[-1]
        else:
            s = parts[0]
        return s + "."

    def stopped_line(self, plain: bool = False) -> str:
        """`plain`: without a web page's words, as the log keeps it."""
        if self.step is None:
            return "Stopped."
        text = self.step.plain if plain and self.step.plain is not None else self.step.text
        return f"Stopped while {_lower_first(text.split(',')[0])}."
