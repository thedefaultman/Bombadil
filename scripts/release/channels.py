#!/usr/bin/env python3
"""The bookkeeping of Bombadil's two package channels, testing and stable (docs/architecture/releases.md).

Each channel is a GitHub release that holds a pacman repository. Next to the packages it holds builds.json, which says
which builds of main the channel has had, newest first:

    {"channel": "testing",
     "builds": [{"id": "2026.12.25-131", "commit": "<40 hex>", "built_at": "2026-12-25T05:31:00Z",
                 "package": "bombadil-2026.12.25-131-any.pkg.tar.zst",
                 "keyring": "bombadil-keyring-20261225-1-any.pkg.tar.zst"}, ...]}

A build's id is the package's version and release (pkgver-pkgrel), and the release number counts the commits of main, so
the ids of one channel order the same way as the commits. A build's files are the two packages and their signatures and,
under the build's own name, the two databases and their signatures (repo-ID.db.tar.zst and so on), so a build can be
promoted to stable after a newer one has replaced it as the channel's current bombadil.db.

    channels.py record FILE --channel C --id ID --commit SHA --built-at T --package P --keyring K [--promoted-at T]
    channels.py files FILE ID                  the asset names of build ID, one a line
    channels.py copy FROM ID TO --channel C --promoted-at T      put build ID of FROM, as it was recorded, into TO
    channels.py has FILE ID                    exit 0 when FILE records the build ID, 1 when it does not
    channels.py newer FILE ID                  exit 1 when FILE already holds a build later than ID (and 2 when FILE cannot be read)
    channels.py newest FILE                    print the id of the newest build in FILE, or nothing when it holds none
    channels.py prune FILE --keep N [--now T --soak-days D]
                                               keep the newest N builds, and with --now and --soak-days also the newest build that
                                               is old enough to be promoted; print the assets no kept build uses
    channels.py choose --testing T --stable S --git-dir D --branch B --now T [--soak-days 3] [--id ID | --newest]

choose prints the id of the build to promote to stable, or nothing, and says on stderr what it decided and why. By the
owner's rule a build reaches stable when it has been in testing for three days and nothing on main has reverted any of
the commits it carries since the build before it in stable. The first build in stable, and a build that is not the
rule's choice, are the owner's call: pass --id or --newest.

An error (a file that is not JSON, a build id that is not VERSION-RELEASE) is an exit status of 2 and a line on stderr, never
a traceback with the status of an answer: the scripts that call this read 1 as an answer ("a later build is already there").
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TIME = "%Y-%m-%dT%H:%M:%SZ"
SOAK_DAYS = 3


def parse_time(text: str) -> datetime:
    return datetime.strptime(text, TIME).replace(tzinfo=timezone.utc)


def order(build_id: str) -> tuple[str, int]:
    """Builds are ordered by package version, then release number (a number, so 99 is before 100)."""
    version, _, release = build_id.rpartition("-")
    if not version or not release.isdigit():
        raise ValueError(f"not a build id (VERSION-RELEASE): {build_id!r}")
    return version, int(release)


def load(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists() or not p.read_text().strip():
        return {"channel": "", "builds": []}
    data = json.loads(p.read_text())
    if not isinstance(data.get("builds"), list):
        raise ValueError(f"{path} has no list of builds")
    return data


def save(path: str | Path, data: dict) -> None:
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def files_of(build: dict) -> list[str]:
    """The assets a build owns in a channel's release, packages first, as a channel's releases name them."""
    ident = build["id"]
    names = [name for package in (build["package"], build["keyring"]) for name in (package, package + ".sig")]
    for kind in ("db", "files"):
        names += [f"repo-{ident}.{kind}.tar.zst", f"repo-{ident}.{kind}.tar.zst.sig"]
    return names


def record(data: dict, channel: str, entry: dict) -> dict:
    builds = [b for b in data.get("builds", []) if b["id"] != entry["id"]]
    builds.append(entry)
    builds.sort(key=lambda b: order(b["id"]), reverse=True)
    return {"channel": channel, "builds": builds}


def prune(data: dict, keep: int, now: datetime | None = None, soak_days: int | None = None) -> tuple[dict, list[str]]:
    """Keeps the newest `keep` builds. With `now` and `soak_days` it also keeps the newest build that has been there long
    enough to be promoted: a channel that takes builds faster than keep / soak_days a day would otherwise have pruned every
    build that could still be chosen, and the three-day rule could never pick one."""
    builds = data["builds"]
    kept, dropped = builds[:keep], builds[keep:]
    if now is not None and soak_days is not None and not any(now - parse_time(b["built_at"]) >= timedelta(days=soak_days) for b in kept):
        old_enough = next((b for b in dropped if now - parse_time(b["built_at"]) >= timedelta(days=soak_days)), None)
        if old_enough is not None:
            kept.append(old_enough)
            dropped = [b for b in dropped if b is not old_enough]
    still_used = {n for b in kept for n in files_of(b)}
    gone: list[str] = []
    for b in dropped:
        for n in files_of(b):
            if n not in still_used and n not in gone:
                gone.append(n)
    return {**data, "builds": kept}, gone


def git(git_dir: str, *args: str) -> str:
    return subprocess.run(["git", "-C", git_dir, *args], check=True, capture_output=True, text=True).stdout


def reverts_since(git_dir: str, branch: str, base: str, candidate: str) -> list[str]:
    """Commits on the branch, after the candidate, that revert a commit the candidate carries on top of base."""
    carried = git(git_dir, "rev-list", f"{base}..{candidate}").split()
    if not carried:
        return []
    found = []
    log = git(git_dir, "log", "--format=%H%x1f%B%x1e", f"{candidate}..{branch}")
    for record_ in log.split("\x1e"):
        sha, _, body = record_.strip().partition("\x1f")
        for m in re.finditer(r"This reverts commit ([0-9a-f]{7,40})", body):
            if any(c.startswith(m.group(1)) for c in carried):
                found.append(sha)
                break
    return found


def choose(testing: dict, stable: dict, now: datetime, git_dir: str, branch: str, soak_days: int = SOAK_DAYS,
          wanted: str | None = None, newest: bool = False, say=lambda text: None) -> str | None:
    builds = testing.get("builds", [])
    if not builds:
        say("testing holds no build yet")
        return None
    current = stable["builds"][0] if stable.get("builds") else None
    if wanted or newest:
        pick = next((b for b in builds if b["id"] == wanted), None) if wanted else builds[0]
        if pick is None:
            say(f"testing holds no build {wanted}")
            return None
        if current and order(pick["id"]) <= order(current["id"]):
            say(f"stable already has {current['id']}, which is not older than {pick['id']}")
            return None
        say(f"promoting {pick['id']} on the owner's call")
        return pick["id"]
    if current is None:
        say("stable has no build yet, and the first one is the owner's call: run Promote with a build")
        return None
    for b in builds:
        if order(b["id"]) <= order(current["id"]):
            break
        age = now - parse_time(b["built_at"])
        if age < timedelta(days=soak_days):
            say(f"{b['id']} has been in testing for {age.days} days and {age.seconds // 3600} hours: under {soak_days} days")
            continue
        reverting = reverts_since(git_dir, branch, current["commit"], b["commit"])
        if reverting:
            say(f"{b['id']} carries a commit that {reverting[0][:12]} reverted: it waits for a build without it")
            continue
        say(f"{b['id']} has been in testing for {age.days} days and nothing carried has been reverted")
        return b["id"]
    say(f"nothing in testing is both older than {soak_days} days and newer than stable's {current['id']}")
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("record")
    p.add_argument("file")
    p.add_argument("--channel", required=True, choices=("testing", "stable"))
    p.add_argument("--id", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--built-at", required=True)
    p.add_argument("--package", required=True)
    p.add_argument("--keyring", required=True)
    p.add_argument("--promoted-at")

    p = sub.add_parser("files")
    p.add_argument("file")
    p.add_argument("id")

    p = sub.add_parser("copy")
    p.add_argument("source")
    p.add_argument("id")
    p.add_argument("file")
    p.add_argument("--channel", required=True, choices=("testing", "stable"))
    p.add_argument("--promoted-at", required=True)

    p = sub.add_parser("newer")
    p.add_argument("file")
    p.add_argument("id")

    p = sub.add_parser("has")
    p.add_argument("file")
    p.add_argument("id")

    p = sub.add_parser("newest")
    p.add_argument("file")

    p = sub.add_parser("prune")
    p.add_argument("file")
    p.add_argument("--keep", type=int, required=True)
    p.add_argument("--now")
    p.add_argument("--soak-days", type=int)

    p = sub.add_parser("choose")
    p.add_argument("--testing", required=True)
    p.add_argument("--stable", required=True)
    p.add_argument("--git-dir", default=".")
    p.add_argument("--branch", default="origin/main")
    p.add_argument("--now", required=True)
    p.add_argument("--soak-days", type=int, default=SOAK_DAYS)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--id")
    group.add_argument("--newest", action="store_true")

    a = ap.parse_args(argv)
    if a.cmd == "record":
        for field in (a.commit,):
            if not re.fullmatch(r"[0-9a-f]{40}", field):
                ap.error("--commit is the full 40-digit hash")
        parse_time(a.built_at)
        order(a.id)
        entry = {"id": a.id, "commit": a.commit, "built_at": a.built_at, "package": a.package, "keyring": a.keyring}
        if a.promoted_at:
            parse_time(a.promoted_at)
            entry["promoted_at"] = a.promoted_at
        save(a.file, record(load(a.file), a.channel, entry))
    elif a.cmd == "files":
        build = next((b for b in load(a.file)["builds"] if b["id"] == a.id), None)
        if build is None:
            print(f"no build {a.id} in {a.file}", file=sys.stderr)
            return 1
        print("\n".join(files_of(build)))
    elif a.cmd == "copy":
        build = next((b for b in load(a.source)["builds"] if b["id"] == a.id), None)
        if build is None:
            print(f"no build {a.id} in {a.source}", file=sys.stderr)
            return 1
        parse_time(a.promoted_at)
        save(a.file, record(load(a.file), a.channel, {**build, "promoted_at": a.promoted_at}))
    elif a.cmd == "newer":
        later = [b["id"] for b in load(a.file)["builds"] if order(b["id"]) > order(a.id)]
        if later:
            print(f"{later[0]} is already published, and is later than {a.id}", file=sys.stderr)
            return 1
    elif a.cmd == "has":
        return 0 if any(b["id"] == a.id for b in load(a.file)["builds"]) else 1
    elif a.cmd == "newest":
        found = load(a.file)["builds"]
        if found:
            print(found[0]["id"])
    elif a.cmd == "prune":
        if (a.now is None) != (a.soak_days is None):
            ap.error("--now and --soak-days go together")
        data, gone = prune(load(a.file), a.keep, parse_time(a.now) if a.now else None, a.soak_days)
        save(a.file, data)
        print("\n".join(gone))
    elif a.cmd == "choose":
        pick = choose(load(a.testing), load(a.stable), parse_time(a.now), a.git_dir, a.branch, a.soak_days,
                      wanted=a.id, newest=a.newest, say=lambda text: print(text, file=sys.stderr))
        if pick:
            print(pick)
    return 0


def run(argv: list[str] | None = None) -> int:
    try:
        return main(argv)
    except (ValueError, KeyError, OSError) as error:   # json.JSONDecodeError is a ValueError
        print(f"Error: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run())
