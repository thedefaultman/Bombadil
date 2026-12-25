"""Undo for the user's own files: the two restore points of /home that go round each turn, and putting back.

The system restore point (snapshots.py) takes / back at the next restart. /home is not in it, so agentd also takes a
"pre" and a "post" restore point of /home round every turn, marked with the number of the turn's system restore point.
"undo" then puts back, at once, the files that pair shows the turn changed, and leaves every one that anything has
changed since. homefiles.py does the comparing and copying, as root (bombadil-home-files); the Brain says which files
the user or an app wrote while the turn ran, and those stay too.

docs/architecture/home-undo.md has the whole design.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import paths, snapshots
from .brain import client as brain_client

HELPER = "bombadil-home-files"
HELPER_SECONDS = 900    # a home with a great many files takes a while to compare; nothing waits for it for ever
WRITTEN_SLACK_S = 5     # the watcher stamps a save when it reads it, and a restore point's time is whole seconds
RUNS_KEEP = 50          # when putting back last wrote files, remembered so its own writes are not taken for yours
OWN_KEEP = 500          # what Bombadil itself wrote for the person (a note), remembered so undo leaves it
_OWN_LOCK = threading.Lock()


def _own_record() -> Path:
    return paths.state_dir() / "own-writes.json"


def own_writes() -> list[tuple[float, str]]:
    """(when, path) of what Bombadil wrote for the person itself, oldest first."""
    try:
        return [(float(t), str(p)) for t, p in json.loads(_own_record().read_text())]
    except (OSError, ValueError, TypeError):
        return []


def own_write(path: Path | str) -> None:
    """Bombadil wrote `path` for the person just now, itself and not in a turn: a "note:" line, or taking one back.
    Written while a turn runs it falls between that turn's restore points, and this is how undo knows that it is not
    the turn's to take back, whether the Brain saw it or not. Never raises: the write is done."""
    record = _own_record()
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        with _OWN_LOCK:
            kept = [*own_writes(), (time.time(), os.path.realpath(path))][-OWN_KEEP:]
            fd, tmp = tempfile.mkstemp(prefix=".own-writes.", dir=record.parent)
            with os.fdopen(fd, "w") as f:
                json.dump(kept, f)
            os.replace(tmp, record)
    except (OSError, ValueError) as e:
        print(f"undo: {record.name}: {type(e).__name__}: {e}", file=sys.stderr)


@dataclass
class Outcome:
    """What putting back did. Paths are from /home, "<user>/Documents/a.txt"."""
    found: bool = False                     # there were restore points of /home for it
    files: list[str] = field(default_factory=list)      # put back or taken away: what to tell of
    left: dict[str, str] = field(default_factory=dict)  # not touched, and why
    failed: dict[str, str] = field(default_factory=dict)
    error: str = ""                         # the whole thing did not happen
    unsure: bool = False                    # the Brain could not say all that was written meanwhile
    removed: list[str] = field(default_factory=list)    # taken away
    written: list[str] = field(default_factory=list)    # put back
    trashed: list[str] = field(default_factory=list)    # taken away into the Trash
    moved: dict[str, list[int]] = field(default_factory=dict)   # path -> [restore point for "redo", what undo left]
    cut: list[list[int]] = field(default_factory=list)  # [pre, post] whose putting back stopped part way
    unended: bool = False                   # a turn on it has no restore point from after it: its files stay
    partly: bool = False                    # "redo" went wrong, but some of what it asked for is back
    turn: str = ""                          # what that turn was asked, for the line

    def add(self, report: dict, want: int, expect: int) -> None:
        self.files += [p for p in report.get("files", []) if p not in self.files]
        for path, why in report.get("left", {}).items():
            self.left.setdefault(path, why)     # the newest turn's reason: its pair is put back first
        self.failed.update(report.get("failed", {}))
        self.removed += [p for p in report.get("removed", []) if p not in self.removed]
        self.written += [p for p in report.get("written", []) if p not in self.written]
        self.trashed += [p for p in report.get("trashed", []) if p not in self.trashed]
        for path in [*report.get("written", []), *report.get("removed", [])]:
            if path in self.moved:
                self.moved[path][1] = want      # an earlier turn of the same restore point took it further back
            else:
                self.moved[path] = [expect, want]

    def redo_record(self) -> list[dict]:
        groups: dict[tuple[int, int], list[str]] = {}
        for path, (want, expect) in self.moved.items():
            groups.setdefault((want, expect), []).append(path)
        return [{"want": want, "expect": expect, "paths": paths} for (want, expect), paths in groups.items()]


def _why(e: Exception) -> str:
    if isinstance(e, subprocess.CalledProcessError):
        lines = str(e.stderr or "").strip().splitlines()
        return (lines[-1] if lines else f"it ended with {e.returncode}")[-200:]
    if isinstance(e, subprocess.TimeoutExpired):
        return "it took too long"
    return str(e)[-200:] or type(e).__name__


class HomeUndo:
    def __init__(self, snaps: snapshots.Snapshots | None = None, runner=subprocess.run, brain=None,
                 home: Path = Path("/home")):
        self.snaps = snaps if snaps is not None else snapshots.Snapshots("home", runner=runner)
        self._run = runner
        self._brain = brain or brain_client.request
        self.home = Path(home)      # what the paths of a report are under (the helper's own /home)

    @property
    def available(self) -> bool:
        return self.snaps.available

    # -- round a turn --

    def before(self, turn: int, root: int, description: str) -> int | None:
        data = {"bombadil_root": root, "turn": turn, "bombadil_at": f"{time.time():.3f}"}
        snap = self.snaps.create(description, kind="pre", data=data)
        return snap.number if snap else None

    def after(self, pre: int, description: str) -> None:
        self.snaps.create(description, kind="post", pre=pre)

    def mark(self, root: int) -> bool:
        """A restore point in the middle of a turn that undid something (the agent, asked to): what the undo put back
        is not that turn's to take back, only what the turn does after it. False when none could be taken."""
        if not self.available:
            return False
        try:
            data = {"bombadil_mid": root, "bombadil_at": f"{time.time():.3f}"}
            return self.snaps.create("undone inside this turn", data=data) is not None
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            print(f"undo: /home restore point: {type(e).__name__}: {e}", file=sys.stderr)
            return False

    # -- putting back --

    def pairs(self, root: snapshots.Snapshot) -> list[tuple[snapshots.Snapshot, snapshots.Snapshot]]:
        """The pre and post of each turn that ran on system restore point `root`, newest first. A turn that undid
        something counts from that moment (mark), not from its beginning."""
        return self._turns(root)[0]

    def _turns(self, root: snapshots.Snapshot) -> tuple[list, bool]:
        """pairs(root), and whether a turn on `root` has a first restore point and no second: it never ended."""
        rows = self.snaps.list(limit=100_000)
        posts = {s.pre: s for s in rows if s.kind == "post"}
        marks = [s.number for s in rows if str((s.data or {}).get("bombadil_mid")) == str(root.number)]
        out, unended = [], False
        for pre in reversed(rows):
            if not (pre.kind == "pre"
                    and str((pre.data or {}).get("bombadil_root")) == str(root.number)
                    # A home restore point older than the system one is from before a reinstall, which starts the
                    # numbers again.
                    and (root.at is None or pre.at is None or pre.at >= root.at - 60)):
                continue
            if pre.number not in posts:
                unended = True
                continue
            post = posts[pre.number]
            mid = max((n for n in marks if pre.number < n < post.number), default=None)
            out.append((pre if mid is None else next(s for s in rows if s.number == mid), post))
        return out, unended

    def changed(self, root: snapshots.Snapshot) -> bool:
        """Did the turns that ran on `root` change any of the user's files? True when that cannot be told."""
        if not self.available:
            return False
        try:
            for pre, post in self.pairs(root):
                rows = self._call("changes", pre.number, post.number, {})
                # What the user or Bombadil itself saved meanwhile (a note) is not the turn's doing.
                saved = set(self._written(pre, post)[0]) if rows else set()
                if any(row["path"] not in saved and not any(s.startswith(row["path"] + "/") for s in saved)
                       for row in rows):
                    return True
            return False
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as e:
            print(f"undo: files: {type(e).__name__}: {e}", file=sys.stderr)
            return True

    def put_back(self, root: snapshots.Snapshot, starting=None) -> Outcome:
        """Put back the files of the turns that ran on `root`. Never raises: undoing the system does not depend
        on it. `starting` is told which restore points are about to be put back, before the first file is touched,
        so that "redo" can reach them even if this is cut off."""
        out = Outcome()
        if not self.available:
            return out
        try:
            pairs, out.unended = self._turns(root)
            out.found = bool(pairs)
            # Asked for all of them first: what putting one back writes is not somebody else's save for the next.
            asked = [(pre, post, *self._written(pre, post)) for pre, post in pairs]
            if asked:
                self._note_run()
                if starting is not None:
                    starting([[pre.number, post.number] for pre, post in pairs])
            for pre, post, leave, covered in asked:
                try:
                    report = self._helper("put", pre.number, post.number, {"leave": leave, "since": pre.at})
                except (OSError, ValueError, TypeError, subprocess.SubprocessError) as e:
                    # A helper that took too long goes on without us: what it moves cannot be told yet.
                    if isinstance(e, subprocess.TimeoutExpired) or self._moved_some(pre.number, post.number):
                        out.cut.append([pre.number, post.number])
                    raise
                out.add(report, want=pre.number, expect=post.number)
                out.unsure = out.unsure or (not covered and bool(report.get("files")))
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as e:
            print(f"undo: files: {type(e).__name__}: {e}", file=sys.stderr)
            out.error = _why(e)
        self._reload_units(out)
        return out

    def _moved_some(self, pre: int, post: int) -> bool:
        """After a putting back that went wrong: is anything as it was before the turn now? True when that cannot
        be told."""
        try:
            return any(row["state"] == "back" for row in self._call("changes", pre, post, {}))
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
            return True

    def redo(self, record: list[dict], cut: list[list[int]] = ()) -> Outcome:
        """Put back what an undo moved, where it is still as the undo left it. `cut` are the [pre, post] of an undo
        that stopped part way and could not say what it had moved: everything that differs between the two is asked
        for, and a file it had not reached is as "post" has it already."""
        out = Outcome(found=bool(record or cut))
        asked, stood, putting = [], None, False
        try:
            groups = [*record, *(self._all_of(pre, post) for pre, post in cut)]
            if groups:
                self._note_run()
            asked = sorted({p for group in groups for p in group["paths"]})
            stood = self._stamps(asked)
            # The oldest state first, so that the newest turn's version is what ends up there.
            for group in sorted(groups, key=lambda g: int(g["want"])):
                want, expect = int(group["want"]), int(group["expect"])
                putting = True
                report = self._helper("put", want, expect, {"paths": list(group["paths"]), "redo": True})
                putting = False
                # A later turn's version is the one that counts: what an earlier one could not do, this one dealt with.
                for path in group["paths"]:
                    out.left.pop(path, None)
                out.add(report, want=want, expect=expect)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as e:
            print(f"redo: files: {type(e).__name__}: {e}", file=sys.stderr)
            out.error = _why(e)
            # Did any of it come back? A helper that took too long goes on without us, so that counts as yes.
            # Otherwise the files say: asking the helper again could fail the way it just did.
            out.partly = ((putting and isinstance(e, subprocess.TimeoutExpired))
                          or (stood is not None and self._stamps(asked) != stood))
        self._reload_units(out)
        return out

    def _stamps(self, asked: list[str]) -> list:
        """Which file is at each path now and when it last changed: another answer later and something moved."""
        stamps = []
        for path in asked:
            try:
                there = os.lstat(self.home / path)
                stamps.append((there.st_ino, there.st_ctime_ns))
            except (OSError, ValueError):
                stamps.append(None)
        return stamps

    def _all_of(self, pre: int, post: int) -> dict:
        """Everything that differs between two restore points, as "redo" asks for it, but what "undo" leaves
        anyway: what you or an app wrote while the turn ran."""
        known = {s.number: s for s in self.snaps.list(limit=100_000)}
        leave = set(self._written(known[pre], known[post])[0]) if pre in known and post in known else set()
        trees = tuple(path for path in leave if path.endswith("/"))
        paths_ = [row["path"] for row in self._call("changes", pre, post, {}, "--whole")]
        return {"want": post, "expect": pre,
                "paths": [p for p in paths_ if p not in leave and not (p + "/").startswith(trees)]}

    def _reload_units(self, out: Outcome) -> None:
        """A turn can leave units of the user's own behind: systemd has to hear that their files moved, and one
        whose file went is stopped, or its timer would go on until the next sign-in."""
        units = [p for p in out.moved if p.split("/")[1:4] == [".config", "systemd", "user"]]
        if not units:
            return
        gone = [p.rsplit("/", 1)[-1] for p in out.removed
                if p in units and p.count("/") == 4 and p.endswith((".timer", ".service", ".path", ".socket"))]
        try:
            if gone:
                self._run(["systemctl", "--user", "stop", *gone], check=False, capture_output=True, timeout=30)
            self._run(["systemctl", "--user", "daemon-reload"], check=False, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"undo: systemd: {type(e).__name__}: {e}", file=sys.stderr)

    def _runs(self) -> list[float]:
        try:
            runs = json.loads((paths.state_dir() / "undo-runs.json").read_text())
            return [float(t) for t in runs]
        except (OSError, ValueError, TypeError):
            return []

    def _note_run(self) -> None:
        record = paths.state_dir() / "undo-runs.json"
        try:
            record.parent.mkdir(parents=True, exist_ok=True)
            record.write_text(json.dumps([*self._runs(), time.time()][-RUNS_KEEP:]))
        except OSError as e:
            print(f"undo: {record.name}: {e}", file=sys.stderr)

    def _call(self, command: str, a: int, b: int, asked: dict, *flags: str):
        done = self._run(["sudo", "-n", HELPER, command, str(a), str(b), *flags], input=json.dumps(asked),
                         check=True, capture_output=True, text=True, timeout=HELPER_SECONDS)
        return json.loads(done.stdout)

    def _helper(self, command: str, a: int, b: int, asked: dict) -> dict:
        report = self._call(command, a, b, asked)
        if not isinstance(report, dict):
            raise TypeError("an answer that was not understood")
        return report

    def _written(self, pre: snapshots.Snapshot, post: snapshots.Snapshot) -> tuple[list[str], bool]:
        """What someone other than the turn wrote while it ran, as paths from /home, and whether the Brain watched
        the whole while. Bombadil's own writes for the person (own_write: a note) are named with or without it.
        Without the Brain nothing else is (a file changed since the turn still stays) and it is not sure."""
        if pre.at is None or post.at is None:
            return [], False
        since, until = pre.at, post.at + WRITTEN_SLACK_S
        try:
            # snapper's time is whole seconds: the moment the restore point was asked for is closer.
            since = max(since, float((pre.data or {}).get("bombadil_at")))
        except (TypeError, ValueError):
            pass
        # Not past a putting back that followed the turn: what that wrote is nobody's save.
        until = min([until, *(t - 0.001 for t in self._runs() if post.at <= t < until)])
        written = [p for t, p in own_writes() if since <= t <= until]
        covered = False
        try:
            # A little past the second restore point: a save just before it can be stamped just after.
            answer = self._brain("written", since=since, until=until, timeout=10.0)
            written += answer.get("paths", [])
            covered = answer.get("covered") is True
        except (brain_client.BrainUnavailable, brain_client.BrainError, AttributeError) as e:
            print(f"undo: the brain did not say who wrote what: {type(e).__name__}: {e}", file=sys.stderr)
        named = [p.removeprefix("/home/") for p in written if isinstance(p, str) and p.startswith("/home/")]
        return list(dict.fromkeys(named)), covered
