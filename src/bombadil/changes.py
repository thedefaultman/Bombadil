"""What changed in the system since a moment: the packages pacman names, and the settings in /etc.

Undo swaps the whole root for a restore point, so everything that changed after that point goes too, whoever
changed it. launcher.py asks here what that would be, to say it before it happens. Best effort: a log that cannot
be read, or a folder of /etc that only root may open, names nothing.
"""

import os
from pathlib import Path

from . import updates

ETC = Path(os.environ.get("BOMBADIL_ETC") or "/etc")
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


def _log_tail() -> list[str] | None:
    """The end of pacman's log, None when it cannot be read."""
    try:
        with updates.pacman_log().open("rb") as f:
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
