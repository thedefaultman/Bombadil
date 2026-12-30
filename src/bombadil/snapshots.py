"""Undo for a system with no guard rails.

Before every agent turn that may touch the system we take a btrfs snapshot through
snapper; "undo that" rolls the root subvolume back to the snapshot taken before the
turn, and homeundo.py puts back the files of /home that the turn changed, from a pair of
restore points of its own. When snapper is not installed (dev machines, tests) everything degrades to
no-ops that report `available = False`.
"""

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import paths

SNAPPER_CONFIGS = Path("/etc/snapper/configs")
STRETCHES_KEPT = 100   # more than the restore points snapper keeps (30), so none of those is forgotten


@dataclass
class Snapshot:
    number: int
    description: str
    at: float | None = None      # when it was taken, when snapper says
    kind: str = "single"         # "pre" and "post" for the pair that goes round a turn
    pre: int | None = None       # a post's pre
    data: dict | None = None     # snapper's userdata


def label_from_hook(text: str, where: str = "remote") -> str:
    """The description of a restore point taken by a Claude Code UserPromptSubmit hook, which is handed
    {"prompt": "..."} on stdin: "turn: remote: <the start of the prompt>". The "turn:" is what undo looks for."""
    try:
        prompt = str(json.loads(text).get("prompt", ""))
    except (ValueError, AttributeError):
        prompt = ""
    prompt = " ".join(prompt.split())
    return f"turn: {where}: {prompt[:60]}".rstrip(": ") if prompt else f"turn: {where}"


def _keep(kept: dict, number: int, value) -> None:
    """Note `value` for restore point `number`, and let the notes written longest ago make room past
    STRETCHES_KEPT. Not the lowest numbers: a refresh starts snapper's numbers again while the home folder keeps
    these files, and a new point's note would be the first to go."""
    kept.pop(str(number), None)
    kept[str(number)] = value
    for old in list(kept)[:-STRETCHES_KEPT]:
        kept.pop(old)


def _stretches() -> dict[str, list[int]]:
    try:
        data = json.loads((paths.state_dir() / "stretches.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k.isdigit() and isinstance(v, list) and all(isinstance(n, int) for n in v)}


def note_stretch(number: int, turns: list[int]) -> None:
    """The turns that ran together on restore point `number` (docs/design/several-tasks.md). Its description names
    only the first; undoing it takes back what each of them learned and promised too."""
    kept = _stretches()
    _keep(kept, number, sorted(set(turns)))
    try:
        paths.replace_text(paths.state_dir() / "stretches.json", json.dumps(kept))
    except OSError:
        pass


def forget_stretch(number: int) -> None:
    """A restore point taken anew: what an older one of the same number stood for is gone."""
    _forget(number, ("stretches.json", _stretches()), ("ends.json", _ends()), ("warned.json", _warned()),
            ("on.json", _on()))


def reopen(number: int) -> None:
    """A turn goes on using restore point `number` (what goes with an update does): when it was over, and whether it
    stands for anything, are said again when that turn is over."""
    _forget(number, ("ends.json", _ends()), ("warned.json", _warned()))


def _forget(number: int, *records: tuple[str, dict]) -> None:
    for name, kept in records:
        if kept.pop(str(number), None) is not None:
            try:
                paths.replace_text(paths.state_dir() / name, json.dumps(kept))
            except OSError:
                pass


def _ends() -> dict[str, float]:
    try:
        data = json.loads((paths.state_dir() / "ends.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k.isdigit() and isinstance(v, (int, float)) and not isinstance(v, bool)}


def note_end(number: int, at: float) -> None:
    """When the turns on restore point `number` were over: what changes after that is not theirs, and going back to
    the point takes it too (changes.py)."""
    kept = _ends()
    _keep(kept, number, at)
    try:
        paths.replace_text(paths.state_dir() / "ends.json", json.dumps(kept))
    except OSError:
        pass


def ended(number: int) -> float | None:
    """When the turns on restore point `number` were over, None when that was not noted."""
    return _ends().get(str(number))


def _on() -> dict[str, dict]:
    try:
        data = json.loads((paths.state_dir() / "on.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k.isdigit() and isinstance(v, dict)}


def _note_on(number: int, change) -> None:
    kept = _on()
    entry = kept.get(str(number), {})
    change(entry)
    _keep(kept, number, entry)
    try:
        paths.replace_text(paths.state_dir() / "on.json", json.dumps(kept))
    except OSError:
        pass


def note_turn(number: int, turn: int, unit: str | None, ask: str) -> None:
    """Task `turn` runs on restore point `number`: the scope its programs are in, by which what pacman did for it is
    told from what somebody else did meanwhile (changes.outside), and what it was asked."""
    def add(entry: dict) -> None:
        others = [t for t in entry.get("turns") or [] if t.get("n") != turn]
        entry["turns"] = [*others, {"n": turn, "unit": unit or "", "ask": ask[:60]}]
    _note_on(number, add)


def note_put_off(number: int, turn: int) -> None:
    """Task `turn` on restore point `number` changed nothing and put itself off (`later`): no undo names it."""
    def mark(entry: dict) -> None:
        entry["turns"] = [{**t, "put_off": True} if t.get("n") == turn else t for t in entry.get("turns") or []]
    _note_on(number, mark)


def put_off(number: int) -> set[int]:
    """The tasks on restore point `number` that only put themselves off."""
    return {t.get("n") for t in turns_on(number) if t.get("put_off")}


def note_remote_busy(number: int) -> None:
    """A remote session was working while the tasks on restore point `number` ran: what it changed then goes back
    with them."""
    _note_on(number, lambda entry: entry.update(remote=True))


def turns_on(number: int) -> list[dict]:
    """The tasks noted on restore point `number`, [] for one from before they were noted."""
    return [t for t in _on().get(str(number), {}).get("turns") or [] if isinstance(t, dict)]


def units_on(number: int) -> set[str] | None:
    """The scopes of the tasks on restore point `number`, None when one of them is not known."""
    units = [t.get("unit") for t in turns_on(number)]
    return set(units) if units and all(units) else None


def remote_busy(number: int) -> bool:
    return bool(_on().get(str(number), {}).get("remote"))


def stretch_of(number: int) -> list[int]:
    """The turns that ran together on restore point `number`, [] when it was one turn's alone."""
    return _stretches().get(str(number), [])


def together(turn: int) -> list[int]:
    """Every turn that shared a restore point with `turn`, itself included."""
    for turns in _stretches().values():
        if turn in turns:
            return turns
    return [turn]


def _when(date) -> float | None:
    """snapper's date, which is this machine's time: "2026-12-24 22:00:07"."""
    try:
        return datetime.fromisoformat(date).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


class Snapshots:
    def __init__(self, config_name: str = "root", runner=subprocess.run, configs_dir: Path = SNAPPER_CONFIGS):
        self.config_name = config_name
        self._run = runner
        self._configs_dir = configs_dir
        self.kept = ""      # where the last rollback kept the root it replaced

    @property
    def available(self) -> bool:
        # The live ISO has snapper but no btrfs root and no config; only an installed system has undo.
        return shutil.which("snapper") is not None and (self._configs_dir / self.config_name).exists()

    def _snapper(self, *args: str) -> str:
        cmd = ["sudo", "snapper", "-c", self.config_name, "--jsonout", *args]
        return self._run(cmd, check=True, capture_output=True, text=True).stdout

    def create(self, description: str, kind: str = "single", pre: int | None = None,
               data: dict | None = None) -> Snapshot | None:
        if not self.available:
            return None
        extra = [] if kind == "single" else ["--type", kind]
        if pre is not None:
            extra += ["--pre-number", str(pre)]
        if data:
            extra += ["--userdata", ",".join(f"{k}={v}" for k, v in data.items())]
        # "number" puts it under snapper's NUMBER_LIMIT, which snapper-cleanup.timer enforces;
        # without it nothing ever deletes the snapshot and they pile up for good.
        out = self._snapper("create", "--print-number", "--cleanup-algorithm", "number", *extra,
                            "--description", description)
        return Snapshot(int(out.strip()), description, kind=kind, pre=pre, data=data)

    def list(self, limit: int = 20) -> list[Snapshot]:
        if not self.available:
            return []
        data = json.loads(self._snapper("list"))
        rows = data.get(self.config_name, [])
        snaps = [Snapshot(r["number"], r.get("description", ""), _when(r.get("date")), r.get("type", "single"),
                          r.get("pre-number"), r.get("userdata") or None) for r in rows if r["number"] != 0]
        return snaps[-limit:]

    def rollback(self, number: int) -> bool:
        """Make snapshot `number` the root subvolume. Takes effect on next boot.

        bombadil-rollback swaps the snapshot in under the name @ (the installer mounts / by
        name), which works with any bootloader, unlike `snapper rollback`'s default-subvolume
        scheme."""
        if not self.available:
            return False
        # Captured: this runs inside the MCP server, whose stdout is the JSON-RPC transport.
        done = self._run(["sudo", "bombadil-rollback", str(number)], check=True, capture_output=True, text=True)
        kept = re.search(r"kept as (@\.undone-[\w.-]+)", str(getattr(done, "stdout", "") or ""))
        self.kept = kept[1] if kept else ""     # the root it replaced, for "redo"
        return True

    def cancel_rollback(self, kept: str = "") -> bool:
        """Before the restart that would apply a rollback: the root it replaced (`kept`, else the newest one kept)
        starts next time after all."""
        if not self.available:
            return False
        which = [kept] if kept else []
        self._run(["sudo", "bombadil-rollback", "undone", *which], check=True, capture_output=True, text=True)
        return True

    def undo_last_turn(self, before: int | None = None) -> Snapshot | None:
        """Roll back to the snapshot taken before the last agent turn.

        Inside a turn ("undo that"), agentd has already snapshotted the state the user wants
        undone and passes that snapshot's number as BOMBADIL_TURN_SNAPSHOT; skip it and newer."""
        if before is None and os.environ.get("BOMBADIL_TURN_SNAPSHOT", "").isdigit():
            before = int(os.environ["BOMBADIL_TURN_SNAPSHOT"])
        for snap in reversed(self.list()):
            if before is not None and snap.number >= before:
                continue
            if snap.description.startswith("turn:"):
                self.rollback(snap.number)
                return snap
        return None


def _warned() -> dict[str, float]:
    try:
        data = json.loads((paths.state_dir() / "warned.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if k.isdigit()} if isinstance(data, dict) else {}


def note_warned(number: int) -> None:
    """The turn on restore point `number` asked for an undo, heard what else it would take and changed nothing:
    "undo" is never about it."""
    kept = _warned()
    _keep(kept, number, time.time())
    try:
        paths.replace_text(paths.state_dir() / "warned.json", json.dumps(kept))
    except OSError:
        pass


def warned() -> set[int]:
    """The restore points of turns that only heard what an undo would take."""
    return {int(k) for k in _warned()}
