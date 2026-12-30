"""What changed in the system since a moment: the packages pacman names, the settings in /etc, what was put in
/usr/local and /opt, the Flatpak apps, and the fixes of Bombadil's own.

Undo swaps the whole root for a restore point, so everything that changed after that point goes too, whoever
changed it. launcher.py asks here what that would be, to say it before it happens. Best effort: a log that cannot
be read, or a folder of /etc that only root may open, names nothing.
"""

import json
import os
from datetime import datetime
from pathlib import Path

from . import updates

ETC = Path(os.environ.get("BOMBADIL_ETC") or "/etc")
ROOT = Path(os.environ.get("BOMBADIL_ROOT") or "/")
# What goes back with a restore point that pacman does not keep a list of. The rest of /var does too (databases, what
# services remember), and is not named.
FOLDERS = ("/usr/local", "/opt")
FLATPAK = "/var/lib/flatpak/app"
LOG_TAIL = 8 * 1024 * 1024   # bytes of pacman.log read, newest last: far more than a restore point is old

# What the system rewrites by itself, which is nobody's change to lose. Paths under /etc, matched whole or as a
# folder; "cups/subscriptions.conf" also covers the ".O" copy beside it.
NOISE = (".pwd.lock", ".updated", "adjtime", "ca-certificates/extracted", "cups/printers.conf",
         "cups/subscriptions.conf", "ld.so.cache", "mtab", "pacman.d/gnupg", "resolv.conf", "ssl/certs",
         "udev/hwdb.bin")


def _noise(rel: str) -> bool:
    return any(rel == n or rel.startswith((n + "/", n + ".")) for n in NOISE)


def _inside(at: float, taken: tuple[float, float] | None) -> bool:
    return taken is not None and taken[0] <= at <= taken[1]


def transactions_log() -> Path:
    """Which unit asked pacman for each change (bombadil-note-transaction, run by pacman)."""
    return Path(os.environ.get("BOMBADIL_TRANSACTIONS") or "/var/log/bombadil-transactions.log")


def _log_tail(path: Path | None = None) -> list[str] | None:
    """The end of pacman's log (or of `path`), None when it cannot be read."""
    try:
        with (path or updates.pacman_log()).open("rb") as f:
            f.seek(max(0, f.seek(0, os.SEEK_END) - LOG_TAIL))
            return f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None


def packages(since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """The packages installed, upgraded or removed after `since`, each once, in the order pacman changed them. What
    changed from `taken[0]` to `taken[1]` is left out: an earlier undo went back over that."""
    from .brain.witnesses import parse_pacman

    names: dict[str, None] = {}
    for line in _log_tail() or []:
        parsed = parse_pacman(line) if "] [ALPM] " in line else None
        if parsed is not None and parsed[3] > since and not _inside(parsed[3], taken):
            names[parsed[0]] = None
    return list(names)


def outside(since: float, until: float, units: set[str], taken: tuple[float, float] | None = None) -> list[str]:
    """The packages changed from `since` to `until` that none of `units` asked pacman for: a terminal, a remote
    session or another program did, while the tasks of one restore point ran. [] when the log cannot say."""
    names: dict[str, None] = {}
    for line in _log_tail(transactions_log()) or []:
        parts = line.split()
        if len(parts) != 3:
            continue
        try:
            at = float(parts[0])
        except ValueError:
            continue
        # (The log keeps whole seconds, so one from the second the restore point was taken in counts.)
        if int(since) <= at <= until + 1 and parts[1].removesuffix(".scope") not in units and not _inside(at, taken):
            names[parts[2]] = None
    return list(names)


def folders(since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """Which of FOLDERS has something written, moved in or unpacked after `since` and not within `taken`. A file
    that was unpacked or moved keeps the time it was last written, so its change time counts too (and what
    pacman installs there is named here as well as by its package)."""
    found = []
    for folder in FOLDERS:
        for where, dirs, names in os.walk(ROOT / folder.lstrip("/")):
            if any(_written(Path(where) / name, since, taken, moved=True) for name in [*dirs, *names]):
                found.append(folder)
                break
    return found


def flatpaks(since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """The Flatpak apps installed or updated after `since` and not within `taken`, by their ids."""
    apps = ROOT / FLATPAK.lstrip("/")
    return sorted({deployed.parts[-4] for deployed in apps.glob("*/*/*/active") if _written(deployed, since, taken)})


def _written(path: Path, since: float, taken: tuple[float, float] | None, moved: bool = False) -> bool:
    try:
        s = path.lstat()
    except OSError:
        return False
    at = max(s.st_mtime, s.st_ctime) if moved else s.st_mtime
    return at > since + 1 and not _inside(at, taken)


def only_added(since: float, named: set[str]) -> bool:
    """Did the installs of `named` since `since` bring nothing else up to date? False when pacman's log cannot say: it
    has to show that something was put in, and no upgrade of a package that was not asked for."""
    from .brain.witnesses import parse_pacman

    put_in = False
    for line in _log_tail() or []:
        parsed = parse_pacman(line) if "] [ALPM] " in line else None
        if parsed is None or parsed[3] <= since - 1 or parsed[2] == "remove":   # (the log keeps whole seconds)
            continue
        if parsed[2] == "upgrade" and " reinstalled " not in line and parsed[0] not in named:
            return False
        put_in = True
    return put_in


def fingerprint() -> dict[str, tuple]:
    """What is under /etc now, by path: enough to see later that something was added, removed, renamed, given other
    rights or written. What the system rewrites by itself is left out. A folder that cannot be listed (only root may)
    shows by its own time, which moves when something in it is added or removed."""
    found: dict[str, tuple] = {}
    folders = [""]
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(ETC / folder) as entries:
                listed = list(entries)
        except OSError:
            try:
                s = os.stat(ETC / folder)
                found[folder] = (s.st_mode, s.st_uid, s.st_gid, s.st_mtime_ns)
            except OSError:
                pass
            continue
        for entry in listed:
            rel = f"{folder}/{entry.name}" if folder else entry.name
            if _noise(rel):
                continue
            try:
                s = entry.stat(follow_symlinks=False)
                if entry.is_dir(follow_symlinks=False):
                    folders.append(rel)     # (its own time moves with what the system rewrites in it)
                    found[rel] = (s.st_mode, s.st_uid, s.st_gid)
                else:
                    found[rel] = (s.st_mode, s.st_uid, s.st_gid, s.st_size, s.st_mtime_ns)
            except OSError:
                continue
    return found


def settings(since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """What under /etc was written after `since` and not within `taken`, by its first name: ["NetworkManager",
    "fstab"]. A file removed since leaves nothing to see."""
    found: dict[str, None] = {}
    folders = [""]
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(ETC / folder) as entries:
                for entry in entries:
                    rel = f"{folder}/{entry.name}" if folder else entry.name
                    if _noise(rel):
                        continue
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            folders.append(rel)
                        # A second of slack: a restore point and a file written for it can share one.
                        elif (at := entry.stat(follow_symlinks=False).st_mtime) > since + 1 and not _inside(at, taken):
                            found[rel.split("/", 1)[0]] = None
                    except OSError:
                        continue
        except OSError:
            continue
    return sorted(found)


def fixes(since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """The fixes of Bombadil's own (fixes.py) put in after `since`, not within `taken`, and still in, by their titles,
    oldest first. Their files and records are on the system's disk, so a restore point takes them out with the rest."""
    # "made" is when it was first put in; "put" moves each time an update has it put back.
    return _fixes("made", lambda record, made: record["status"] == "kept" and made > since + 1
                  and not _inside(made, taken))


def unfixed(point: float, since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """The fixes that were in at `point` and have been taken out or set aside after `since`, not within `taken`, by
    their titles: going back to a restore point taken at `point` puts them in again."""
    def gone(record: dict, ended: float) -> bool:
        return (record["status"] in ("reverted", "aside") and ended > since + 1 and not _inside(ended, taken)
                and _time(record["made"]) <= point + 1)
    return _fixes("ended", gone)


def _time(said: str) -> float:
    return datetime.strptime(said, "%Y-%m-%dT%H:%M:%S%z").timestamp()


def _fixes(key: str, wanted) -> list[str]:
    """The titles of the fixes' records that `wanted` takes, given the time each has under `key`, in that order."""
    records = Path(os.environ.get("BOMBADIL_ROOT") or "/") / "var/lib/bombadil/fixes"
    found: list[tuple[float, str]] = []
    for path in records.glob("*/meta.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            at = _time(record[key])
            if wanted(record, at):
                found.append((at, str(record.get("title") or record["id"])))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return [title for _, title in sorted(found)]
