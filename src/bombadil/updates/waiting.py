"""What is waiting to be updated: packages, security fixes, Flatpaks and AUR programs.

`checkupdates` (pacman-contrib) looks in a private copy of the package lists, so a look never leaves the computer in
the half state that `pacman -Sy` does. Security fixes come from arch-audit, which knows the Arch security tracker;
that tracker is thin, so the count is often zero and a zero is not a promise.
"""

import json
import os
import shutil
import tempfile
import urllib.parse
from pathlib import Path

from . import aur, capture


class CheckFailed(Exception):
    """The package servers could not be asked."""


def database() -> str:
    """The private copy of the package lists that checkupdates keeps, which pacman can be asked about. It is in the
    person's own cache and not under a name in /tmp that another account could make first: root's pacman reads it."""
    if found := os.environ.get("CHECKUPDATES_DB"):
        return found
    return str(Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "bombadil" / "checkup-db")


def packages(download: bool = False) -> list[tuple[str, str, str]]:
    """(name, the version here, the new one). `download` also puts the packages in pacman's cache (needs root)."""
    cmd = ["checkupdates", "--nocolor", *(["-d"] if download else [])]
    Path(database()).parent.mkdir(parents=True, exist_ok=True)
    r = capture(cmd, timeout=1800 if download else 180, env={"CHECKUPDATES_DB": database()})
    if r.returncode == 2:
        return []
    if r.returncode != 0:
        raise CheckFailed(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "could not look")
    out = []
    for line in r.stdout.splitlines():
        words = line.split()
        if len(words) == 4 and words[2] == "->":
            out.append((words[0], words[1], words[3]))
    return out


def sizes() -> dict[str, int]:
    """name -> bytes of the package, of everything the update takes, new dependencies too. An empty cache is named,
    or pacman says 0 for the ones the quiet look has fetched already."""
    with tempfile.TemporaryDirectory() as empty:
        r = capture(["pacman", "-Sup", "--dbpath", database(), "--cachedir", empty, "--print-format", "%n|%s"])
    out = {}
    for line in r.stdout.splitlines():
        name, _, size = line.partition("|")
        if size.isdigit():
            out[name] = int(size)
    return out


def files(names: list[str]) -> list[str]:
    """Where these packages are in pacman's cache, once downloaded; nothing when one of them is not there."""
    r = capture(["pacman", "-Sp", "--dbpath", database(), "--print-format", "%l", *names])
    lines = r.stdout.split()
    if r.returncode != 0 or not lines or not all(line.startswith("file://") for line in lines):
        return []
    return [urllib.parse.unquote(line.removeprefix("file://")) for line in lines]


def known() -> set[str]:
    """Every package name the repositories have."""
    r = capture(["pacman", "-Slq", "--dbpath", database()])
    return set(r.stdout.split()) if r.returncode == 0 else set()


def installed() -> set[str]:
    r = capture(["pacman", "-Qq"])
    return set(r.stdout.split()) if r.returncode == 0 else set()


def security(updated: set[str]) -> set[str]:
    """Which of these have a security fix waiting. Nothing when arch-audit cannot say."""
    r = capture(["arch-audit", "--upgradable", "--json"], timeout=60)
    if r.returncode != 0:
        return set()
    try:
        rows = json.loads(r.stdout or "[]")
    except ValueError:
        return set()
    if not isinstance(rows, list):
        return set()
    return {n for row in rows if isinstance(row, dict) for n in row.get("packages") or () if n in updated}


def flatpaks_now() -> list[str] | None:
    """The apps from Flatpak with something newer, or None when that cannot be asked."""
    if shutil.which("flatpak") is None:
        return []
    r = capture(["flatpak", "remote-ls", "--updates", "--app", "--columns=name"], timeout=60)
    return [line.strip() for line in r.stdout.splitlines() if line.strip()] if r.returncode == 0 else None


def flatpaks() -> list[str]:
    return flatpaks_now() or []


def from_aur() -> list[tuple[str, str, str]]:
    return aur.outdated()
