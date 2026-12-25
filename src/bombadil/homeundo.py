"""Undo for the user's own files: the two restore points of /home that go round each turn, and putting back.

The system restore point (snapshots.py) takes / back at the next restart. /home is not in it, so agentd also takes a
"pre" and a "post" restore point of /home round every turn, marked with the number of the turn's system restore point.
"undo" then puts back, at once, the files that pair shows the turn changed, and leaves every one that anything has
changed since. homefiles.py does the comparing and copying, as root (bombadil-home-files); the Brain says which files
the user or an app wrote while the turn ran, and those stay too.

docs/architecture/home-undo.md has the whole design.
"""

import json
import subprocess
import sys
from dataclasses import dataclass, field

from . import snapshots
from .brain import client as brain_client

HELPER = "bombadil-home-files"
HELPER_SECONDS = 900    # a home with a great many files takes a while to compare; nothing waits for it for ever


@dataclass
class Outcome:
    """What putting back did. Paths are from /home, "<user>/Documents/a.txt"."""
    found: bool = False                     # there were restore points of /home for it
    files: list[str] = field(default_factory=list)      # put back or taken away: what to tell of
    left: dict[str, str] = field(default_factory=dict)  # not touched, and why
    failed: dict[str, str] = field(default_factory=dict)
    error: str = ""                         # the whole thing did not happen
    removed: list[str] = field(default_factory=list)    # taken away
    moved: dict[str, list[int]] = field(default_factory=dict)   # path -> [restore point for "redo", what undo left]

    def add(self, report: dict, want: int, expect: int) -> None:
        self.files += [p for p in report.get("files", []) if p not in self.files]
        self.left.update(report.get("left", {}))
        self.failed.update(report.get("failed", {}))
        self.removed += [p for p in report.get("removed", []) if p not in self.removed]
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
    def __init__(self, snaps: snapshots.Snapshots | None = None, runner=subprocess.run, brain=None):
        self.snaps = snaps if snaps is not None else snapshots.Snapshots("home", runner=runner)
        self._run = runner
        self._brain = brain or brain_client.request

    @property
    def available(self) -> bool:
        return self.snaps.available

    # -- round a turn --

    def before(self, turn: int, root: int, description: str) -> int | None:
        snap = self.snaps.create(description, kind="pre", data={"bombadil_root": root, "turn": turn})
        return snap.number if snap else None

    def after(self, pre: int, description: str) -> None:
        self.snaps.create(description, kind="post", pre=pre)

    # -- putting back --

    def pairs(self, root: snapshots.Snapshot) -> list[tuple[snapshots.Snapshot, snapshots.Snapshot]]:
        """The pre and post of each turn that ran on system restore point `root`, newest first."""
        rows = self.snaps.list(limit=100_000)
        posts = {s.pre: s for s in rows if s.kind == "post"}
        return [(s, posts[s.number]) for s in reversed(rows)
                if s.kind == "pre" and s.number in posts and str((s.data or {}).get("bombadil_root")) == str(root.number)
                # A home restore point older than the system one is from before a reinstall, which starts the
                # numbers again.
                and (root.at is None or s.at is None or s.at >= root.at - 60)]

    def put_back(self, root: snapshots.Snapshot) -> Outcome:
        """Put back the files of the turns that ran on `root`. Never raises: undoing the system does not depend
        on it."""
        out = Outcome()
        if not self.available:
            return out
        try:
            pairs = self.pairs(root)
            out.found = bool(pairs)
            for pre, post in pairs:
                report = self._helper("put", pre.number, post.number, {"leave": self._written(pre, post)})
                out.add(report, want=pre.number, expect=post.number)
        except (OSError, ValueError, TypeError, subprocess.SubprocessError) as e:
            print(f"undo: files: {type(e).__name__}: {e}", file=sys.stderr)
            out.error = _why(e)
        self._reload_units(out)
        return out

    def redo(self, record: list[dict]) -> Outcome:
        """Put back what an undo moved, where it is still as the undo left it."""
        out = Outcome(found=bool(record))
        try:
            for group in record:
                want, expect = int(group["want"]), int(group["expect"])
                report = self._helper("put", want, expect, {"paths": list(group["paths"])})
                out.add(report, want=want, expect=expect)
        except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as e:
            print(f"redo: files: {type(e).__name__}: {e}", file=sys.stderr)
            out.error = _why(e)
        self._reload_units(out)
        return out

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

    def _helper(self, command: str, a: int, b: int, asked: dict) -> dict:
        done = self._run(["sudo", "-n", HELPER, command, str(a), str(b)], input=json.dumps(asked), check=True,
                         capture_output=True, text=True, timeout=HELPER_SECONDS)
        report = json.loads(done.stdout)
        if not isinstance(report, dict):
            raise ValueError("an answer that was not understood")
        return report

    def _written(self, pre: snapshots.Snapshot, post: snapshots.Snapshot) -> list[str]:
        """What someone other than the turn wrote while it ran, as the Brain saw it, as paths from /home. Without
        the Brain nothing is named: a file changed since the turn still stays."""
        if pre.at is None or post.at is None:
            return []
        try:
            answer = self._brain("written", since=pre.at, until=post.at + 1, timeout=10.0)
            paths = answer.get("paths", [])
        except (brain_client.BrainUnavailable, brain_client.BrainError, AttributeError) as e:
            print(f"undo: the brain did not say who wrote what: {type(e).__name__}: {e}", file=sys.stderr)
            return []
        return [p.removeprefix("/home/") for p in paths if isinstance(p, str) and p.startswith("/home/")]
