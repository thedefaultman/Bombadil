"""What changed in the system since a moment: the packages pacman names, the settings in /etc, and the fixes of
Bombadil's own.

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


def packages(since: float, taken: tuple[float, float] | None = None) -> list[str]:
    """The packages installed, upgraded or removed after `since`, each once, in the order pacman changed them. What
    changed from `taken[0]` to `taken[1]` is left out: an earlier undo went back over that."""
    from .brain.witnesses import parse_pacman

    try:
        with updates.pacman_log().open("rb") as f:
            f.seek(max(0, f.seek(0, os.SEEK_END) - LOG_TAIL))
            tail = f.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    names: dict[str, None] = {}
    for line in tail.splitlines():
        parsed = parse_pacman(line) if "] [ALPM] " in line else None
        if parsed is not None and parsed[3] > since and not _inside(parsed[3], taken):
            names[parsed[0]] = None
    return list(names)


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
    records = Path(os.environ.get("BOMBADIL_ROOT") or "/") / "var/lib/bombadil/fixes"
    found: list[tuple[float, str]] = []
    for path in records.glob("*/meta.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["status"] != "kept":
                continue        # taken out again, or in Bombadil since an update
            # "made" is when it was first put in; "put" moves each time an update has it put back.
            at = datetime.strptime(record["made"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
            if at > since + 1 and not _inside(at, taken):
                found.append((at, str(record.get("title") or record["id"])))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return [title for _, title in sorted(found)]
