"""`bombadil-updates-check`: the quiet look, run by a system timer. It downloads and counts, and installs nothing.

The answer goes to /var/lib/bombadil/updates.json, which the card behind the clock and the welcome line read. A look
that cannot reach the servers leaves the last answer where it is. It runs as root for the download into pacman's cache.
The lists it looks in are private copies (checkupdates), so a look never leaves the computer half-synced.
"""

import argparse
import http.client
import os
import sys
from pathlib import Path

from .. import paths
from . import capture, load_marker, news, now, waiting, write_json
from .run import pacman_lock, pacman_running

# Where root looks: its own folder, not a name in /tmp that anyone could have made first.
ROOT_DB = "/var/cache/bombadil/checkup-db"

# NetworkManager's Metered property: 1 says the link is metered, 3 that it guesses so.
_METERED = {"1", "3"}


def metered() -> bool:
    r = capture(["busctl", "get-property", "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager",
             "org.freedesktop.NetworkManager", "Metered"], timeout=10)
    words = r.stdout.split()
    return r.returncode == 0 and len(words) == 2 and words[1] in _METERED


def look(download: bool) -> dict | None:
    """What is waiting now, or None when it could not be asked."""
    downloaded = False
    try:
        updates = waiting.packages()
        if download and updates:
            try:
                waiting.packages(download=True)
                downloaded = True
            except waiting.CheckFailed as e:
                print(f"could not download ahead: {e}", file=sys.stderr)
    except waiting.CheckFailed as e:
        print(f"could not look: {e}", file=sys.stderr)
        return None
    flatpaks = waiting.flatpaks()
    old = waiting.from_aur()
    names = {name for name, _, _ in updates}
    notes = []
    if updates:
        try:
            items = news.parse(news.fetch())
        except (OSError, ValueError, http.client.HTTPException):
            items = []
        marker = load_marker()
        done = set(marker.get("news_done") or [])
        notes = news.relevant(items, news.since_of(marker), waiting.installed(), waiting.known(), done)
    return {"count": len(updates) + len(flatpaks) + len(old), "security": len(waiting.security(names)),
            "checked": int(now()), "packages": [list(u) for u in updates], "flatpak": flatpaks,
            "aur": [list(a) for a in old], "downloaded": downloaded,
            "news": [{"id": i.id, "title": i.title} for i in notes]}


def seed_marker() -> None:
    """Write down when this system was last up to date, while its log still tells it: an undo of the first update then
    brings back a mark from before it."""
    path = paths.updated_file()
    if not path.exists() and (at := news.last_full_update()):
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, {"updated": at})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bombadil-updates-check", description="Count what is waiting to be updated.")
    parser.add_argument("--no-download", action="store_true", help="count only; fetch no packages")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if Path(os.environ.get("BOMBADIL_LIVE_MARKER") or "/run/archiso").exists():
        return 0
    if pacman_lock().exists() and pacman_running():
        return 0          # something is installing: what is waiting is about to change
    if os.geteuid() == 0:
        os.environ.setdefault("CHECKUPDATES_DB", ROOT_DB)
        Path(os.environ["CHECKUPDATES_DB"]).parent.mkdir(parents=True, exist_ok=True)
        seed_marker()
    download = not args.no_download and not metered()
    found = look(download)
    if found is not None:
        path = paths.updates_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, found)
    return 0
