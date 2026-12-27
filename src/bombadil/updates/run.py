"""`bombadil-update`: the update itself, one plain line at a time.

It runs as an ordinary "!command" turn, so it has its restore point, the live line from its output and Undo. What it
does, in order: look, check for room and for a note from Arch, download (which Stop may end, and which changes nothing),
install in a system unit that Stop cannot reach, and say what happened in one line.

Stop cannot reach the install on purpose: pacman interrupted during the hooks before it installs has already removed the
kernel image that the hooks after it would make again, and interrupted halfway it leaves files its database does not
know about. docs/architecture/updates.md has the tests behind this.

Exit codes: 0 done (or nothing to do), 1 it failed, 3 Arch says a step is needed first, 130 it was stopped.
"""

import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .. import awake, paths, procs
from . import (
    INSTALL_UNIT,
    RECORD,
    aur,
    capture,
    load_marker,
    log_dir,
    news,
    news_args,
    now,
    plural,
    waiting,
)
from .pacman import NAMES, Progress, failure_words

KERNELS = ("linux", "linux-lts", "linux-zen", "linux-hardened")
KEYRINGS = ("archlinux-keyring", "bombadil-keyring")
# What a restart is for, when one of these changed. The first two are said.
RESTARTS = (
    (KERNELS, "new kernel"), (("systemd",), "a new system manager"), (("glibc",), "a new base library"),
    (("nvidia-open", "nvidia-utils", "nvidia-open-dkms"), "new graphics drivers"),
    (("amd-ucode", "intel-ucode"), "processor fixes"), (("hyprland",), "a new desktop"), (("bombadil",), "Bombadil's new version"),
)
# What of Bombadil's own package only a restart of the computer (or a new sign-in) puts to use: units and boot files,
# what the desktop and the terminal server run or read as they start, and the lists of units to turn on. Its services
# read the rest when they start again, so an update that changes only the rest asks for Bombadil to restart, not the
# computer.
AT_BOOT = ("/usr/lib/systemd/", "/usr/lib/udev/", "/usr/lib/initcpio/", "/usr/lib/sysusers.d/", "/usr/lib/tmpfiles.d/",
           "/usr/lib/NetworkManager/", "/etc/mkinitcpio.conf.d/", "/etc/grub.d/", "/etc/default/grub.d/",
           "/usr/share/bombadil/share/hypr/", "/usr/share/bombadil/share/xdg/", "/usr/share/bombadil/greetd/",
           "/usr/share/bombadil/enable.", "/usr/share/bombadil/nvidia-power")
ONLY_BOMBADIL = ["Bombadil's new version"]
# Named first in the closing line when they changed.
FIRST = ("bombadil", "chromium", "thunderbird", "hyprland")
# dkms builds a driver for the new kernel in a hook that ends well also when the build failed: these lines are all it says.
DKMS_FAILED = re.compile(r"==> WARNING: `dkms install .* -k (\S+)' exited \d+|==> ERROR: Missing (\S+) kernel headers for module")
# An install that loses its power halfway can leave no kernel to start: below this much battery it does not begin.
LOW_BATTERY = 20
# Runs as root in the install unit, or as a plain child where there is no systemd. It writes down how pacman ended,
# for the update that follows the log, and keeps the computer awake while pacman works: `handle-suspend-key` is what
# bombadil-sleep and logind look for before they put it to sleep at a person's word or key.
INSTALL_SCRIPT = """\
status=$1
shift
rm -f "$status"
inhibit() {
    systemd-inhibit --what=shutdown:sleep:handle-power-key:handle-suspend-key:handle-lid-switch \\
        --who=Bombadil --why="Installing an update" --mode=block "$@"
}
if inhibit true 2>/dev/null; then
    inhibit stdbuf -oL "$@"
else
    stdbuf -oL "$@"
fi
code=$?
echo "$code" > "$status"
exit "$code"
"""


def records() -> bool:
    """Is agentd reading? It asks for what it needs in lines of their own, which are never shown."""
    return os.environ.get("BOMBADIL_UPDATE_RECORDS") == "1"


def say(line: str) -> None:
    print(line, flush=True)


def emit(record: dict) -> None:
    if records():
        print(RECORD + json.dumps(record), flush=True)


def detail(line: str) -> None:
    """A line for Details, not for the line above the pill."""
    if records():
        emit({"detail": line})
    else:
        say(line)


LIVE = "This is the live system. Install Bombadil to disk to get updates."


class Failed(Exception):
    """The update cannot go on; the text is what the person is told."""


def live() -> bool:
    return Path(os.environ.get("BOMBADIL_LIVE_MARKER") or "/run/archiso").exists()


def enough_power() -> None:
    """Nothing is installed on a battery that may not last. A computer with no battery, or one that says nothing, goes on."""
    left = awake.battery_left()
    if left is not None and left < LOW_BATTERY and not awake.external_power():
        raise Failed(f"The battery is at {left}%. Plug this computer in, then update.")


def boot_id() -> str:
    """This start of the computer's id, "" when the kernel does not say."""
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def undo_waiting() -> bool:
    """Has an "undo" yet to be applied by a restart? What is installed now would be undone with it."""
    try:
        marker = json.loads((paths.state_dir() / "undo.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(isinstance(marker, dict) and marker.get("boot") and marker.get("boot") == boot_id())


def pacman_lock() -> Path:
    return Path(os.environ.get("BOMBADIL_PACMAN_LOCK") or str(procs.PACMAN_LOCK))


def proc_root() -> Path:
    """Where the running programs are read from: /proc, or a folder a test made."""
    return Path(os.environ.get("BOMBADIL_PROC") or "/proc")


def pacman_running() -> bool:
    """Is a pacman at work on the system's own database? One that looks in a private copy of the lists (checkupdates,
    or the quiet look's download) is not."""
    def private(argv: list[str]) -> bool:
        return any(a in ("-b", "--dbpath") or a.startswith("--dbpath=") for a in argv)
    running = procs.all_procs(proc_root()).values()
    return any(p.comm == "pacman" and not private(p.cmdline.split("\0")) for p in running)


def mark(changes: dict) -> None:
    """Write down in the system what this update did to it (updates.load_marker)."""
    data = {**load_marker(), **changes}
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json") as f:
        json.dump(data, f)
        f.flush()
        r = capture(["sudo", "-n", "install", "-D", "-m", "644", f.name, str(paths.updated_file())], timeout=30)
    if r.returncode != 0:
        detail(f"Could not write {paths.updated_file()}: {r.stderr.strip()}")


def unit_active() -> bool:
    r = capture(["systemctl", "is-active", f"{INSTALL_UNIT}.service"], timeout=10)
    return r.stdout.strip() in ("active", "activating", "deactivating")


def use_unit() -> bool:
    return os.environ.get("BOMBADIL_UPDATE_NO_UNIT") != "1" and Path("/run/systemd/system").exists()


def own_unit() -> str:
    """The unit this runs in (the scope of the task that asked for the update), "" when it cannot be told."""
    try:
        text = Path(os.environ.get("BOMBADIL_CGROUP") or "/proc/self/cgroup").read_text()
    except OSError:
        return ""
    return next((line.rsplit("/", 1)[-1] for line in text.splitlines() if line.startswith("0::")), "")


def status_file() -> Path:
    return log_dir() / "update.status"


def log_file() -> Path:
    return log_dir() / "update.log"


def free_bytes() -> int:
    forced = os.environ.get("BOMBADIL_FREE_BYTES")
    return int(forced) if forced else shutil.disk_usage("/").free


def room_needed(download: int) -> int:
    """The download, what it unpacks to and what the restore points keep of the old files."""
    return 4 * download + (1 << 30)


def gigabytes(n: int) -> str:
    return f"{n / 1e9:.1f} GB"


def join(words: list[str]) -> str:
    return words[0] if len(words) < 2 else ", ".join(words[:-1]) + " and " + words[-1]


# -- what a person calls things --

def desktop_name(path: Path) -> str:
    """The Name of an app's .desktop file, or "" for one that is not shown anywhere."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    values, section = {}, ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line
        elif section == "[Desktop Entry]" and "=" in line:
            key, _, value = line.partition("=")
            values.setdefault(key.strip(), value.strip())
    if values.get("NoDisplay") == "true" or values.get("Hidden") == "true" or values.get("Type", "Application") != "Application":
        return ""
    return values.get("Name", "")


def package_files(packages: list[str]) -> dict[str, list[str]]:
    if not packages:
        return {}
    out: dict[str, list[str]] = {}
    for line in capture(["pacman", "-Ql", *packages], timeout=60).stdout.splitlines():
        package, _, path = line.partition(" ")
        if path and not path.endswith("/"):
            out.setdefault(package, []).append(path)
    return out


def app_names(files: dict[str, list[str]]) -> dict[str, str]:
    """package -> what the app it brings is called."""
    names = {}
    for package, paths_ in files.items():
        entries = [p for p in paths_ if "/share/applications/" in p and p.endswith(".desktop")]
        entries.sort(key=lambda p: (package not in Path(p).stem.lower(), len(p), p))
        for p in entries:
            if name := desktop_name(Path(p)):
                names[package] = name
                break
    return names


def to_reopen(files: dict[str, list[str]], names: dict[str, str], root: Path | None = None) -> list[str]:
    """The apps still running their old files (their maps say "(deleted)" after pacman replaced them)."""
    root = root or proc_root()
    owner = {f: package for package, paths_ in files.items() if package in names for f in paths_}
    found: set[str] = set()
    for entry in root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != os.getuid():
                continue
            maps = (entry / "maps").read_text(errors="replace")
        except OSError:
            continue
        for line in maps.splitlines():
            if line.endswith(" (deleted)"):
                parts = line.split(None, 5)
                if len(parts) == 6 and (package := owner.get(parts[5].removesuffix(" (deleted)"))):
                    found.add(names[package])
    return sorted(found)


def kernel_replaced(release: str | None = None) -> bool:
    """Is the running kernel one that no package has any more? (kernel-modules-hook keeps its modules until a restart.)"""
    image = Path(os.environ.get("BOMBADIL_MODULES") or "/usr/lib/modules") / (release or os.uname().release) / "vmlinuz"
    return image.exists() and capture(["pacman", "-Qqo", str(image)]).returncode != 0


def at_boot_files() -> dict[str, str] | None:
    """Bombadil's files that only a restart of the computer puts to use, each with what is in it. None when they cannot
    be read, which leaves the restart asked for."""
    files = package_files(["bombadil"]).get("bombadil", [])
    if not files:
        return None
    root = os.environ.get("BOMBADIL_ROOT") or ""
    found = {}
    for path in files:
        if not path.removeprefix(root).startswith(AT_BOOT):
            continue
        try:
            found[path] = (os.readlink(path) if os.path.islink(path)
                           else hashlib.sha256(Path(path).read_bytes()).hexdigest())
        except OSError:
            return None
    return found


def restart_owed() -> bool:
    """Did an update since this start of the computer ask for a restart of it? Until it happens, an update that
    changes only what Bombadil's services read does not say the computer stays on."""
    marker = load_marker()
    if "restart_due" in marker:
        return bool(marker["restart_due"]) and marker["restart_due"] == boot_id()
    # Written by a version that kept no record of it, and asked for a restart after every update of Bombadil.
    try:
        booted = time.time() - float(Path("/proc/uptime").read_text().split()[0])
        return float(marker.get("updated") or 0) > booted
    except (OSError, ValueError, IndexError, TypeError):
        return False


def restart_reasons(changed: set[str]) -> list[str]:
    reasons = [words for packages, words in RESTARTS if changed & set(packages)]
    if "new kernel" not in reasons and kernel_replaced():
        reasons.insert(0, "new kernel")
    return reasons[:2]


def closing_line(changed: list[str], names: dict[str, str], security: int, extra: int, restart: list[str],
                 reopen: list[str], reload: bool = False) -> str:
    """"Updated 214 things: Chromium, Hyprland and 4 security fixes. Restart to finish: new kernel." """
    total = len(changed) + extra
    wanted = [p for p in FIRST if p in changed] + sorted((p for p in changed if p in names and p not in FIRST),
                                                        key=lambda p: names[p].lower())
    named = [names.get(p) or NAMES.get(p) or p for p in wanted[:2]]
    if security:
        named.append(plural(security, "security fix", "security fixes"))
    if total == 1:
        one = (names.get(changed[0]) or NAMES.get(changed[0]) or changed[0]) if changed else "1 thing"
        line = f"Updated {one}" + (", a security fix." if security else ".")
    else:
        # One name after a colon would read as if that were all of them.
        lead = ", including " if len(named) == 1 else ": "
        line = f"Updated {total} things" + (f"{lead}{join(named)}." if named else ".")
    if restart:
        return line + f" Restart to finish: {join(restart)}."
    if reload:
        line += " Restart Bombadil to use its new version; the computer stays on."
    if reopen:
        line += f" Reopen {join(reopen[:2])} to use the new version."
    return line


class Update:
    def __init__(self, news_done: list[str]):
        self.news_done = news_done
        self.progress = Progress()
        self.versions: dict[str, tuple[str, str]] = {}    # name -> (the old version, the new one)
        self.security: set[str] = set()
        self.names: dict[str, str] = {}
        self.files: dict[str, list[str]] = {}
        self.broken: list[str] = []      # what a setup step that failed was doing
        self.at_boot: dict[str, str] | None = None      # Bombadil's boot-only files before it was updated
        self.owed = restart_owed()                      # asked before anything is written down about this update
        self.errors: list[str] = []      # pacman's and its hooks' own error lines
        self.keys: list[tuple[str, str]] = []      # the steps that installed the signing keys, ahead of the rest
        self.aur: list = []
        self.changed = False
        self._said = ""

    # -- running commands --

    def _line(self, line: str) -> None:
        words = self.progress.feed(line)
        if line.startswith(("error:", "==> ERROR")):
            self.errors.append(line.strip()[:300])
        if "error: command failed to execute correctly" in line:
            self.broken.append(self.progress.doing or "a setup step")
        # (The old kernel's folder may be there too, brought back by kernel-modules-hook. Nothing has to build for it.)
        if (m := DKMS_FAILED.match(line)) and not kernel_replaced(m[1] or m[2]):
            self.broken.append(self.progress.doing or "a setup step")
            if m[1]:
                self.errors.append(line.strip()[:300])
        if self.progress.steps and not self.changed:
            self.changed = True
            emit({"changed": True})
        if words and words != self._said:
            self._said = words
            say(words)

    def child(self, cmd: list[str]) -> tuple[int, str]:
        """A command that Stop may end: its lines feed the progress. Returns (exit code, all it said)."""
        lines: list[str] = []
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="replace")
        except OSError as e:
            return 127, str(e)
        assert p.stdout is not None
        for line in p.stdout:
            lines.append(line)
            self._line(line)
        return p.wait(), "".join(lines[-200:])

    def follow(self, running) -> str:
        """Read the install's log as it grows until `running()` says the install is over."""
        position, held, seen = 0, b"", []
        while True:
            going = running()
            try:
                with open(log_file(), "rb") as f:
                    f.seek(position)
                    data = f.read()
                    position = f.tell()
            except OSError:
                data = b""
            held += data
            *lines, held = held.split(b"\n")
            for raw in lines:
                line = raw.decode(errors="replace")
                seen.append(line + "\n")
                self._line(line)
            if not going:
                break
            time.sleep(0.2)
        if held:
            line = held.decode(errors="replace")
            seen.append(line)
            self._line(line)
        return "".join(seen[-200:])

    def install(self, pacman: list[str]) -> tuple[int, str]:
        """Run pacman where Stop cannot reach it. Returns (exit code, what it said)."""
        pacman = ["pacman", *pacman, "--noconfirm", "--noprogressbar"]
        env = ["env", "LC_ALL=C", "SNAP_PAC_SKIP=y"]
        if not use_unit():
            return self.child(["sudo", "-n", *env, "sh", "-c", INSTALL_SCRIPT, "sh", str(status_file()), *pacman])
        capture(["sudo", "-n", "install", "-d", "-m", "755", str(log_dir())])
        capture(["sudo", "-n", "rm", "-f", str(status_file()), str(log_file())])
        cmd = ["sudo", "-n", "systemd-run", f"--unit={INSTALL_UNIT}", "--wait", "--collect", "--quiet",
               "--description=Bombadil: installing an update",
               f"--property=StandardOutput=truncate:{log_file()}", "--property=StandardError=inherit",
               "--property=UMask=0022",
               # A shutdown that gets past the inhibitor waits for pacman rather than stopping it.
               "--property=KillSignal=SIGCONT", "--property=TimeoutStopSec=20min",
               "--setenv=LC_ALL=C", "--setenv=SNAP_PAC_SKIP=y",
               # pacman runs in that unit, which no task's restore point names: its hook is told who asked.
               *([f"--setenv=BOMBADIL_ASKED_BY={unit}"] if (unit := own_unit()) else []),
               "--", "sh", "-c", INSTALL_SCRIPT, "sh", str(status_file()), *pacman]
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                             text=True, errors="replace")
        output = self.follow(lambda: p.poll() is None)
        client = p.stderr.read() if p.stderr else ""
        code = self.ended()
        if code is None:
            return (p.returncode or 1), output + client
        return code, output

    def ended(self) -> int | None:
        try:
            return int(status_file().read_text().strip())
        except (OSError, ValueError):
            return None

    # -- the steps --

    def run(self) -> int:
        if live():
            say(LIVE)
            emit({"nothing": True})
            return 0
        if undo_waiting():
            raise Failed("An undo is waiting for a restart. Restart first, then update.")
        if use_unit() and unit_active():
            return self.attach()
        if use_unit():
            # The quiet look may be downloading into the same cache.
            capture(["sudo", "-n", "systemctl", "stop", "bombadil-updates-check.service"], timeout=60)
        if pacman_lock().exists():
            if pacman_running():
                raise Failed("Something else is installing. Try again when it is done.")
            capture(["sudo", "-n", "rm", "-f", str(pacman_lock())])   # nothing holds it: a stopped install left it
        say("Looking for updates")
        try:
            updates = waiting.packages()
        except waiting.CheckFailed as e:
            detail(f"checkupdates: {e}")
            raise Failed("I could not reach the package servers, so nothing was changed.") from None
        flatpaks = waiting.flatpaks()
        self.aur = waiting.from_aur()     # asked now, so that nothing slow comes after the install
        self.versions = {name: (old, new) for name, old, new in updates}
        if not updates and not flatpaks:
            return self.nothing()
        if updates:
            code = self.pacman_updates(updates)
            if code != 0:
                return code
        updated = []
        if flatpaks:
            if changed := self.changed_packages():
                # Stopped from here on, the system itself is updated, and may want its restart.
                restart, reload = self.restarts(set(changed))
                emit({"phase": "apps", "restart": restart, "reload": reload})
            updated = self.flatpak(flatpaks)
        return self.finish(updated, [a for a in flatpaks if a not in updated])

    def nothing(self) -> int:
        old = self.aur
        restart = ["new kernel"] if kernel_replaced() else []
        tail = f" Restart to finish: {join(restart)}." if restart else ""
        if restart:
            emit({"receipt": {"things": 0, "restart": restart}})
        if old:
            emit({"aur": old})
            say(f"Nothing to install from Arch. {plural(len(old), 'program')} built from the AUR "
                f"{'is' if len(old) == 1 else 'are'} older than what is there.{tail}")
        else:
            emit({"nothing": True})
            say(f"Everything is up to date.{tail}")
        refresh_counts()
        return 0

    def pacman_updates(self, updates: list[tuple[str, str, str]]) -> int:
        names = [name for name, _, _ in updates]
        sizes = waiting.sizes()
        need = room_needed(sum(sizes.values()))
        if free_bytes() < need:
            raise Failed(f"The disk is too full to update: it needs about {gigabytes(need)} free and has "
                         f"{gigabytes(free_bytes())}. Nothing was changed.")
        if not self.news_done:  # (a step that is done is written down first, or it would be asked for again)
            enough_power()
        if code := self.news():
            return code
        enough_power()
        self.security = waiting.security(set(names))
        self.files = package_files(names)
        self.names = app_names(self.files)
        self.progress = Progress(self.names)
        keys = [name for name in names if name in KEYRINGS]
        if keys and (code := self.install_keys(keys)):
            return code
        self.download()
        enough_power()          # (a long download on battery)
        if "bombadil" in names:
            self.at_boot = at_boot_files()      # as they are, to see whether this update changes one of them
        emit({"phase": "install"})
        code, output = self.install(["-Syu"])
        emit({"phase": "done"})
        if code != 0:
            return self.failed(code, output)
        self.packages_in()
        return 0

    def install_keys(self, keys: list[str]) -> int:
        """The signing keys first, or the packages signed with a new key could not be checked. They are fetched with
        the private copy of the lists and installed from the file, so the system's own lists are not touched: a
        `pacman -Sy` without the upgrade leaves a computer that the next install can break."""
        say("Updating Arch's keys")
        self.download(keys)
        if not (files := waiting.files(keys)):
            raise Failed("The update could not download Arch's keys. Nothing was changed.")
        emit({"phase": "install"})
        code, output = self.install(["-U", "--needed", *files])
        emit({"phase": "look"})
        if code != 0:
            return self.failed(code, output)
        before, self.progress = self.progress, Progress(self.names)
        self.keys, self.progress.pacnew = before.steps, before.pacnew
        return 0

    def restarts(self, changed: set[str]) -> tuple[list[str], bool]:
        """What a restart of the computer is for, and whether restarting Bombadil is enough instead: when its own new
        version is the only reason, and nothing of it that only a start of the computer reads has changed."""
        reasons = restart_reasons(changed)
        if reasons == ONLY_BOMBADIL and not self.owed and self.at_boot is not None and at_boot_files() == self.at_boot:
            return [], True
        return reasons, False

    def packages_in(self):
        """The packages are in: written down at once, with the restart they owe, because a Stop in what comes after
        (the Flatpak apps) ends this before finish() can say so."""
        restart, _ = self.restarts(set(self.changed_packages()))
        mark({"updated": now(), **({"restart_due": boot_id()} if restart or self.owed else {})})

    def changed_packages(self) -> list[str]:
        return [package for _, package in [*self.keys, *self.progress.steps]]

    def news(self) -> int:
        """3 when Arch posted a note that may need a step here; 0 to go on."""
        marker = load_marker()
        done = list(marker.get("news_done") or [])
        dealt = [key for key in self.news_done if key != "all"]
        try:
            items = news.parse(news.fetch())
        except (OSError, ValueError, http.client.HTTPException):
            detail("Arch's news could not be read.")
            return 0
        found = news.relevant(items, news.since_of(marker), waiting.installed(), waiting.known(), {*done, *dealt})
        if "all" in self.news_done or not found:
            if self.news_done:
                new = [*dealt, *(i.key for i in found)]
                mark({"news_done": [*(k for k in done if k not in new), *new][-50:]})
            return 0
        emit({"news": [{"id": i.key, "title": i.title, "text": f"{i.text}\n{i.id}"} for i in found],
              "args": news_args([*dealt, *(i.key for i in found)])})
        say(f"Arch says a step may be needed first: {found[0].title}")
        if not records():
            for i in found:
                say(f"  {i.title}\n  {i.id}")
            say("Read it and do what it asks, then run: bombadil-update --news-done all")
        return 3

    def download(self, only: list[str] | None = None) -> None:
        """Fetch the packages (all of the update's, or `only` these) into the cache from a private copy of the lists,
        so stopping here changes nothing."""
        emit({"phase": "download"})
        code, output = self.child(["sudo", "-n", "env", "LC_ALL=C", "stdbuf", "-oL", "pacman",
                                   "-Sw" if only else "-Suw", "--dbpath", waiting.database(), "--logfile", "/dev/null",
                                   "--noconfirm", "--noprogressbar", *(only or [])])
        if code != 0:
            if code in (130, -2):
                raise KeyboardInterrupt
            detail(output.strip()[-1500:])
            kept = "Arch's keys were updated; nothing else was" if self.keys else "Nothing was changed"
            raise Failed(f"The update could not download: {failure_words(output).lower()}. {kept}.")

    def failed(self, code: int, output: str) -> int:
        detail(output.strip()[-2000:])
        why = failure_words(output)
        done, total = self.progress.done, self.progress.total
        if done:
            mark({"restart_due": boot_id()})    # part of it is in: nothing here can tell which part needs a restart
            say(f"The update failed after {done} of {max(total, done)}: {why.lower()}. Undo goes back to before it.")
        else:
            kept = "Only Arch's keys were updated" if self.keys and self.progress.steps == [] else "Nothing was installed"
            say(f"The update failed: {why.lower()}. {kept}.")
        return 1

    def flatpak(self, apps: list[str]) -> list[str]:
        """Update the apps from Flatpak. Returns the ones that are up to date now."""
        say(f"Updating {apps[0]}" + (f" and {len(apps) - 1} more from Flatpak" if len(apps) > 1 else " from Flatpak"))
        r1 = capture(["flatpak", "update", "--user", "--assumeyes", "--noninteractive"], timeout=1800)
        r2 = capture(["sudo", "-n", "flatpak", "update", "--system", "--assumeyes", "--noninteractive"], timeout=1800)
        updated = apps
        if r1.returncode != 0 or r2.returncode != 0:
            detail("Some apps from Flatpak did not update: " + (r2.stderr or r1.stderr).strip()[-500:])
            left = waiting.flatpaks_now()
            updated = [] if left is None else [a for a in apps if a not in left]
        if updated:
            self.changed = True
            emit({"changed": True})
        return updated

    def attach(self) -> int:
        """An update is installing already (its turn was lost, or a routine and you both asked): watch that one."""
        say("An update is already installing. Following it")
        emit({"phase": "install"})
        output = self.follow(unit_active)
        emit({"phase": "done"})
        code = self.ended()
        if code not in (0, None):
            return self.failed(code, output)
        if code == 0:
            self.packages_in()
        self.aur = waiting.from_aur()
        return self.finish([], [])

    def finish(self, flatpaks: list[str], missed: list[str]) -> int:
        """The one line at the end: what changed (`flatpaks` of the apps did, `missed` did not)."""
        changed = self.changed_packages()
        if not self.files and changed:
            self.files = package_files(changed)
            self.names = app_names(self.files)
        stayed = f"{plural(len(missed), 'app')} from Flatpak did not update: see Details." if missed else ""
        if not changed and not flatpaks:
            if not missed:
                return self.nothing()
            say(stayed)
            return 1
        after = package_files(changed) if changed else {}
        files = {p: [*self.files.get(p, []), *after.get(p, [])] for p in set(changed)}
        names = {**self.names, **app_names(files)}
        restart, reload = self.restarts(set(changed)) if changed else ([], False)
        if changed:
            mark({"restart_due": boot_id() if restart or self.owed else ""})
        reopen = [] if restart else to_reopen(files, names)
        security = len(self.security & set(changed))
        self.details(changed, names, flatpaks)
        # With a setup step that failed, the restart is not asked for: what it would start may be broken.
        line = closing_line(changed, names, security, len(flatpaks), [] if self.broken else restart,
                            [] if self.broken else reopen, reload and not self.broken)
        if self.broken:
            steps = plural(len(self.broken), "setup step")
            line += f" {steps} failed ({self.broken[0]}): see Details before you restart."
            detail(f"Setup steps that failed: {', '.join(self.broken)}")
            for error in self.errors[:8]:
                detail(f"  {error}")
        if stayed:
            line += f" {stayed}"
        emit({"receipt": {"things": len(changed) + len(flatpaks), "restart": restart, "reopen": reopen,
                          "reload": reload,
                          "pacnew": self.progress.pacnew, "aur": self.aur, "broken": self.broken}})
        say(line)
        refresh_counts()      # after the line: a Stop from here on loses nothing
        return 0

    def details(self, changed: list[str], names: dict[str, str], flatpaks: list[str]) -> None:
        def row(p: str) -> str:
            old, new = self.versions.get(p, ("", ""))
            return f"  {names.get(p) or p}" + (f"  {old} -> {new}" if new else "")
        apps = sorted({p for p in changed if p in names}, key=lambda p: names[p].lower())
        fixes = sorted(self.security & set(changed))
        ours = [p for p in changed if p.startswith("bombadil")]
        system = sorted(set(changed) & (set(KERNELS) | {"systemd", "glibc", "mesa", "hyprland", "grub", "mkinitcpio",
                                                        "linux-firmware"}))
        shown = set(apps) | set(fixes) | set(ours) | set(system)
        for title, group in (("Apps", apps), ("Security fixes", fixes), ("Bombadil", ours), ("System", system)):
            if group:
                detail(title)
                for p in group:
                    detail(row(p))
        rest = [p for p in changed if p not in shown]
        if rest:
            detail(f"Everything else: {plural(len(rest), 'package')}")
            detail("  " + " ".join(sorted(rest)))
        if flatpaks:
            detail("From Flatpak: " + ", ".join(flatpaks))
        if self.progress.pacnew:
            detail("New default settings are beside yours, for merging: " + " ".join(self.progress.pacnew))


def refresh_counts() -> None:
    """Count again, so the clock card and the welcome line stop saying what was just installed. It asks the network,
    so it is left to the system to do and the update does not wait for it."""
    check = ["bombadil-updates-check", "--no-download"]
    if use_unit():
        check = ["systemd-run", "--no-block", "--collect", "--quiet",
                 "--description=Bombadil: counting what waits", *check]
    capture(["sudo", "-n", *check], timeout=300)


def _aur(argv: list[str]) -> int:
    try:
        if argv[0] == "aur-diff" and len(argv) == 2:
            say(aur.diff(argv[1]))
            return 0
        if argv[0] == "aur-build" and len(argv) == 3:
            return aur.build(argv[1], argv[2])
    except aur.AurError as e:
        say(str(e))
        return 1
    say("bombadil-update aur-diff NAME, or bombadil-update aur-build NAME COMMIT")
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0].startswith("aur-"):
        return _aur(argv)
    parser = argparse.ArgumentParser(prog="bombadil-update", description="Update this computer, one line at a time.")
    parser.add_argument("--news-done", default="", help="Arch notes already dealt with (ids, or all)")
    args = parser.parse_args(argv)
    update = Update([x for x in args.news_done.split(",") if x])
    try:
        return update.run()
    except Failed as e:
        say(str(e))
        return 1
    except KeyboardInterrupt:
        return 130
