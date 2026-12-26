"""A start that fails goes back by itself, and says what it undid.

GRUB counts the starts in `grubenv` on the EFI partition (/etc/grub.d/12_bombadil_recovery): a start that
is not marked good counts, after one of them the menu shows, after two it picks a way back. The way back is
an entry that loads a restore point's own kernel and initramfs with `bombadil.rollback=N`, and a small unit in
that initramfs runs bombadil-rollback before the system is mounted (/usr/lib/initcpio/bombadil). This module
is the half that runs on the started system, as root, from three units:

  bombadil-boot-snapshot.service  `bombadil-boot early`: a picture of the system as it started, and, after a
                                  way back, a note of what it undid
  bombadil-boot-ok.service        `bombadil-boot watch`: once the desktop is up, the start is good: the count goes
                                  back to nothing and that picture is the last start that worked
  bombadil-restore-points.path    `bombadil-boot note`: the restore points the boot menu offers

The menu and the count live on the EFI partition, which no undo changes. Recovery needs no model, no network, no
desktop and no part of agentd. `bombadil-boot off` turns the automatic part off, until `bombadil-boot on`.
"""

import json
import os
import re
import signal
import subprocess
import sys
import time
import tomllib
import unicodedata
from datetime import datetime
from pathlib import Path

# The variables this puts in GRUB's blocks. The GRUB script reads exactly these. The changes' words are what the
# person asked for, so they go in a block inside the disk (menu_env), not in grubenv on the EFI partition.
TRY = "bombadil_try"
GOOD, GOOD_AT = "bombadil_good", "bombadil_good_at"
PREV, PREV_AT = "bombadil_prev", "bombadil_prev_at"
STEPS = 3   # the newest changes the menu offers to take back, bombadil_t1..t3 with labels bombadil_l1..l3
ALL_VARS = [GOOD, GOOD_AT, PREV, PREV_AT] + [f"bombadil_{k}{i}" for i in range(1, STEPS + 1) for k in "tl"]
WORDS = tuple(f"bombadil_l{i}" for i in range(1, STEPS + 1))
SAFE = "bombadil.safe=1"   # the safe graphics entry's (/etc/grub.d/11_bombadil_safe_graphics)
ARGS = "bombadil_args"     # the kernel line that last reached the desktop, for the ways back (its own block)
# What the boot loader and the ways back put on the kernel line for one start, which is not kept in ARGS.
ONE_START = ("BOOT_IMAGE=", "initrd=", "root=", "rootflags=", "bombadil.rollback=", "bombadil.auto=", "bombadil.safe=")

PICTURE = "Bombadil started"          # the description of the restore point of a start
LABEL_CHARS = 40                      # a label in grubenv and in the boot menu
FORGIVE_SECONDS = 30                  # a restart this soon after power-on, on purpose, does not count
WAIT_SECONDS = 30 * 60                # how long the watch waits for the desktop before it gives up
STABLE_SECONDS = 15                   # up this long, in one piece, is a start that worked
NO_SCREEN_STABLE_SECONDS = 90         # longer when there is no screen to draw on (a closed lid)
USER = "user"
UID = 1000


class Paths:
    """Where the pieces are. The tests give it another root."""

    def __init__(self, root: str | os.PathLike = "/", env: dict | None = None):
        env = os.environ if env is None else env
        root = Path(env.get("BOMBADIL_RECOVERY_ROOT", root))
        self.root = root
        self.esp = root / "efi"
        self.grubenv = self.esp / "grub" / "grubenv"
        self.menu_env = root / "var/log/bombadil/boot-menu.env"   # in @log: no undo changes it
        self.args_env = root / "var/log/bombadil/boot-args.env"   # a block of its own: a kernel line is long
        self.state = root / "var/lib/bombadil/recovery"
        self.armed = self.state / "armed"         # this system can mark a start as good (GRUB reads it)
        self.untried = self.state / "untried"     # a way back put this system in and it has not reached the desktop
        self.menu_due = self.state / "menu-due"   # bombadil-rollback swapped this root in: the menu is another's
        self.switched_off = root / "var/log/bombadil/recovery-off"   # `bombadil-boot off`; in @log, so no undo lifts it
        self.note = self.state / "note.json"      # what the last way back undid
        self.run = root / "run/bombadil-recovery"
        self.candidate = self.run / "candidate"
        self.rolled_back = root / "run/bombadil-recovery/rolled-back"   # written by the initramfs unit
        self.initrd_ready = root / "run/bombadil-recovery/initrd-ready"
        self.snapshots = root / ".snapshots"
        self.home = root / "home" / USER
        self.turns = self.home / ".local/state/bombadil/turns.jsonl"
        self.undo_marker = self.home / ".local/state/bombadil/undo.json"
        self.config = [root / "etc/bombadil/config.toml", self.home / ".config/bombadil/config.toml"]
        self.cmdline = root / "proc/cmdline"
        self.uptime = root / "proc/uptime"
        self.boot_id = root / "proc/sys/kernel/random/boot_id"


def put_back_already(old: dict | None, number: int) -> list[int]:
    """The turns from restore point `number` on whose files the undo that wrote the marker `old` has put back: the
    marker that replaces it keeps them as "filed", or the next "undo" would go over them again and call its own
    work changes made since."""
    try:
        first = int(old["snapshot"])
        done = {int(n) for n in old.get("filed") or []}
        done |= set(range(first, max(first, int(old.get("covered") or 0)) + 1))
        done -= {int(n) for n in old.get("asked") or []} | {int(old.get("owed") or 0)}
    except (TypeError, KeyError, ValueError):
        return []
    return sorted(n for n in done if n >= number)


def _read(path: Path, default: str = "") -> str:
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return default


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    kw.setdefault("capture_output", True)
    kw.setdefault("text", True)
    return subprocess.run(cmd, check=False, **kw)


class Recovery:
    def __init__(self, paths: Paths | None = None, runner=run, clock=time.monotonic, sleep=time.sleep,
                 now=time.time, out=print):
        self.p = paths or Paths()
        self.run = runner
        self.clock, self.sleep, self.now, self.out = clock, sleep, now, out

    # -- what this system is -------------------------------------------------------------------------

    def installed(self) -> bool:
        """A Bombadil with layout 1: GRUB on the EFI partition, restore points of the system."""
        return (self.p.esp / "grub" / "grub.cfg").is_file() and self.p.snapshots.is_dir()

    def enabled(self) -> bool:
        """`recovery = false` in either config file, or `bombadil-boot off`, turns the automatic way back off."""
        if self.p.switched_off.exists():
            return False
        value = True
        for path in self.p.config:
            try:
                value = tomllib.loads(path.read_text()).get("recovery", value)
            except (OSError, ValueError):
                pass
        return value is not False

    def desktop_expected(self) -> bool:
        """Was this start meant to reach the desktop? A rescue or text-only start is not a failed one."""
        words = _read(self.p.cmdline).split()
        if any(w.startswith("systemd.unit=") or w in ("single", "rescue", "emergency", "1", "3", "s") for w in words):
            return False
        r = self.run(["systemctl", "get-default"])
        return r.returncode != 0 or r.stdout.strip() in ("", "graphical.target")

    # -- GRUB's blocks -------------------------------------------------------------------------------

    def record_args(self) -> None:
        """Keep the kernel line of this start, which reached the desktop: the ways back boot with it, not with
        what grub.cfg says now, which the change that broke a start may have written. GRUB splits the line at
        spaces, so one with quotes in it is not kept and the ways back use grub.cfg's."""
        words = [w for w in _read(self.p.cmdline).split() if w not in ("rw", "ro") and not w.startswith(ONE_START)]
        line = " ".join(words)
        if not self.p.args_env.is_file():
            self.p.args_env.parent.mkdir(parents=True, exist_ok=True)
            self.run(["grub-editenv", str(self.p.args_env), "create"])
        splits = bool(line) and not set(line) & set("\"'\\")
        if not splits or self.run(["grub-editenv", str(self.p.args_env), "set", f"{ARGS}={line}"]).returncode != 0:
            self.run(["grub-editenv", str(self.p.args_env), "unset", ARGS])   # none is better than an old one

    def ensure_env(self) -> None:
        if not self.p.grubenv.is_file():
            self.run(["grub-editenv", str(self.p.grubenv), "create"])
        if not self.p.menu_env.is_file():
            self.p.menu_env.parent.mkdir(parents=True, exist_ok=True)
            self.run(["grub-editenv", str(self.p.menu_env), "create"])

    def read_env(self) -> dict[str, str] | None:
        """GRUB's variables, or None when the block on the EFI partition cannot be read."""
        r = self.run(["grub-editenv", str(self.p.grubenv), "list"])
        if r.returncode != 0:
            return None
        env = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
        words = self.run(["grub-editenv", str(self.p.menu_env), "list"])
        if words.returncode == 0:
            env.update((line.split("=", 1) for line in words.stdout.splitlines() if "=" in line))
        return env

    def write_env(self, values: dict[str, str | None]) -> bool:
        """Set the given variables and unset the ones given as None. False when a block is full or cannot be
        written."""
        ok = True
        for path, mine in ((self.p.menu_env, {k: v for k, v in values.items() if k in WORDS}),
                           (self.p.grubenv, {k: v for k, v in values.items() if k not in WORDS})):
            gone = [k for k, v in mine.items() if v in (None, "")]
            here = [f"{k}={v}" for k, v in mine.items() if v not in (None, "")]
            if gone:
                ok = self.run(["grub-editenv", str(path), "unset", *gone]).returncode == 0 and ok
            if here:
                ok = self.run(["grub-editenv", str(path), "set", *here]).returncode == 0 and ok
        return ok

    # -- restore points and turns --------------------------------------------------------------------

    def restore_points(self) -> list[dict]:
        """Snapper's restore points of the system, oldest first: number, description, date."""
        r = self.run(["snapper", "--no-dbus", "--iso", "-c", "root", "--jsonout", "list"])
        if r.returncode != 0:
            return []
        try:
            rows = json.loads(r.stdout).get("root", [])
        except ValueError:
            return []
        return [{"number": row["number"], "description": row.get("description", ""), "date": row.get("date", "")}
                for row in rows if row.get("number")]

    def can_go_back_to(self, number: int) -> bool:
        """Does this restore point hold everything a way back needs: a kernel of its own, an initramfs
        with the unit that swaps, and the units that mark a start as good?"""
        snap = self.p.snapshots / str(number) / "snapshot"
        return all((snap / f).is_file() for f in (
            "boot/vmlinuz-linux", "boot/initramfs-linux.img", "usr/lib/initcpio/install/bombadil-recovery",
            "usr/lib/systemd/system/bombadil-boot-ok.service"))

    def turns(self) -> list[dict]:
        rows = []
        try:
            lines = self.p.turns.read_text(errors="replace").splitlines()
        except OSError:
            return rows
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("snapshot"), int):
                rows.append(row)
        return rows

    def rows_by_point(self) -> dict[int, dict]:
        return {row["snapshot"]: row for row in self.turns()}

    def changes_since(self, number: int, points: list[dict], include: bool = False) -> list[dict]:
        """The restore points of turns (undo's own prefix) after `number` that stand before a change,
        newest first. A turn with no row was cut off, so what it did is not known: it counts."""
        rows, together, every = self.rows_by_point(), self.stretches(), self.turns()

        def before_a_change(point: dict) -> bool:
            members = together.get(str(point["number"]), [])
            if turn_number(point["description"]) not in members:
                return _changed(row_of(point, rows))
            # Tasks that ran together share the point: it counts if any of them changed something, or left no row.
            theirs = {row.get("n"): row for row in every if row["snapshot"] == point["number"]}
            return any(_changed(theirs.get(n)) for n in members)
        return [s for s in reversed(points)
                if (s["number"] > number or (include and s["number"] == number))
                and s["description"].startswith("turn:") and before_a_change(s)]

    def stretches(self) -> dict[str, list]:
        """The turns that ran together, by restore point (snapshots.note_stretch writes them beside turns.jsonl)."""
        try:
            data = json.loads(self.p.turns.with_name("stretches.json").read_text(errors="replace"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in data.items() if isinstance(v, list)} if isinstance(data, dict) else {}

    # -- the start that worked -----------------------------------------------------------------------

    def early(self) -> None:
        """Before the desktop: note what a way back undid, then take the picture of the system as it
        started. Also the picture's own housekeeping: one that no start turned out good for is deleted."""
        if not self.installed():
            return
        self.ensure_env()
        self.p.run.mkdir(parents=True, exist_ok=True)
        self.note_way_back()
        env = self.read_env()
        if env is not None:   # unreadable: which pictures are the good ones is unknown, so none is deleted
            for s in self.restore_points():
                if s["description"] == PICTURE and str(s["number"]) not in (env.get(GOOD), env.get(PREV)):
                    self.delete(s["number"])
        self.p.candidate.unlink(missing_ok=True)
        # GRUB counts only where something will set the count back.
        armable = self.enabled() and self.run(["systemctl", "is-enabled", "bombadil-boot-ok.service"]).returncode == 0
        if not armable:
            self.disarm()
        # Without the unit in the initramfs that just started there is nothing a way back could use.
        if self.enabled() and self.p.initrd_ready.is_file():
            # The marker goes in before the picture, so going back to even the first start of all keeps counting.
            if armable:
                self.arm()
            r = self.run(["snapper", "--no-dbus", "-c", "root", "create", "--description", PICTURE, "--print-number"])
            if r.returncode == 0 and r.stdout.strip().isdigit():
                self.p.candidate.write_text(r.stdout.strip() + "\n")

    def delete(self, number: int) -> None:
        self.run(["snapper", "--no-dbus", "-c", "root", "delete", str(number)])

    def mark_good(self) -> None:
        """This start worked: the count goes back to nothing and the picture of it becomes the last good start."""
        env = self.read_env() or {}
        picture = _read(self.p.candidate)
        values: dict[str, str | None] = {TRY: "0"}
        dropped: list[str] = []
        if picture.isdigit() and self.can_go_back_to(int(picture)):
            points = self.restore_points()
            # A number left from another set of restore points (a refresh put back) is not a picture of a start,
            # and it is not ours to delete.
            pictures = {str(s["number"]) for s in points if s["description"] == PICTURE}
            old_good, old_prev = (n if n in pictures else "" for n in (env.get(GOOD, ""), env.get(PREV, "")))
            new_prev, prev_at = old_prev, env.get(PREV_AT, "")
            # The last good start stays as the earlier one only when something changed since: two pictures of the
            # same system would offer the same way back twice.
            # What an undo or a way back took back is not in this system, so it is no change between the two.
            gone_from = self.undone_from()
            before = int(picture) if gone_from is None else min(int(picture), gone_from)
            if old_good.isdigit() and old_good != picture and any(
                    s["number"] < before for s in self.changes_since(int(old_good), points)):
                new_prev, prev_at = old_good, env.get(GOOD_AT, "")
            when = next((s["date"] for s in points if str(s["number"]) == picture), "")
            values.update({GOOD: picture, GOOD_AT: day_and_time(when) or day_and_time_of(self.now()),
                           PREV: new_prev or None, PREV_AT: (prev_at or None) if new_prev else None})
            dropped = [n for n in (old_good, old_prev) if n.isdigit() and n not in (picture, new_prev)]
        if not self.write_env(values):
            return
        self.record_args()
        for number in dict.fromkeys(dropped):
            self.delete(int(number))
        self.p.candidate.unlink(missing_ok=True)
        self.arm()
        self.note()

    def arm(self) -> None:
        """GRUB counts the starts that are not marked good while this file is in the system."""
        self.p.state.mkdir(parents=True, exist_ok=True)
        self.p.armed.write_text("GRUB counts the starts of this system that are not marked good.\n")

    def disarm(self) -> None:
        """No counting from the next start, and the count so far is forgotten."""
        self.p.armed.unlink(missing_ok=True)
        if self.p.grubenv.is_file() and (self.read_env() or {}).get(TRY, "") not in ("", "0"):
            self.write_env({TRY: "0"})

    def note(self) -> None:
        """The changes the boot menu offers to take back: the newest ones since the last good start."""
        if not (self.installed() and self.p.grubenv.is_file()):
            return
        env = self.read_env()
        if env is None:
            return
        good = int(env[GOOD]) if env.get(GOOD, "").isdigit() else 0
        points = self.restore_points()
        undone = self.undone_from()
        steps = []
        if good and self.enabled():
            for s in self.changes_since(good, points):
                # A change an undo already took back is not offered again: going "back" to it would redo it.
                if (undone is None or s["number"] < undone) and self.can_go_back_to(s["number"]):
                    steps.append(s)
                if len(steps) == STEPS:
                    break
        values: dict[str, str | None] = {}
        for i in range(1, STEPS + 1):
            step = steps[i - 1] if i <= len(steps) else None
            values[f"bombadil_t{i}"] = str(step["number"]) if step else None
            values[f"bombadil_l{i}"] = menu_label(step["description"]) if step else None
        if any(env.get(k, "") != (v or "") for k, v in values.items()):
            self.write_env(values)

    def off(self) -> None:
        """No automatic way back: nothing counts, nothing is offered."""
        self.p.armed.unlink(missing_ok=True)
        if self.p.grubenv.is_file():
            self.write_env({TRY: "0", **{k: None for k in ALL_VARS}})

    # -- after a way back ----------------------------------------------------------------------------

    def note_way_back(self) -> None:
        """The initramfs went back to a restore point: say what that undid, where agentd can read it, and
        let the next `undo` go further back rather than to something this already took away."""
        try:
            lines = self.p.rolled_back.read_text().splitlines()
        except OSError:
            return
        said = dict(line.split("=", 1) for line in lines if "=" in line)
        if not said.get("n", "").isdigit():
            return
        n = int(said["n"])
        env = self.read_env() or {}
        points = self.restore_points()
        start = str(n) in (env.get(GOOD), env.get(PREV))
        label = ""
        if not start:
            label = next((env.get(f"bombadil_l{i}", "") for i in range(1, STEPS + 1)
                          if env.get(f"bombadil_t{i}") == str(n)), "")
            if not label:
                label = menu_label(next((s["description"] for s in points if s["number"] == n), ""))
        when = env.get(GOOD_AT, "") if env.get(GOOD) == str(n) else env.get(PREV_AT, "")
        rows = self.rows_by_point()
        taken = [(s, row_of(s, rows)) for s in reversed(self.changes_since(n, points, include=not start))]
        undone = [(row or {}).get("prompt") or s["description"] for s, row in taken]
        # For agentd, which pauses what could redo the change: the routines whose runs changed the system, and what
        # any turn since then set up that runs something. Both from every turn since, also one that changed nothing
        # `undo` could take back.
        since = [s for s in points if (s["number"] > n or (not start and s["number"] == n))
                 and turn_number(s["description"]) is not None]
        turns = [[turn_number(s["description"]), _epoch(s["date"])] for s in since]
        routines = sorted({str(row["routine"]) for s in since
                           if (row := row_of(s, rows)) and row.get("routine")
                           and (row.get("undo") or row.get("irreversible") or row.get("provider") == "shell")})
        note = {
            "id": _read(self.p.boot_id) or str(int(self.now())),
            "at": int(self.now()),
            "ok": said.get("ok") == "1",
            "auto": said.get("auto") == "1",
            "snapshot": n,
            "kind": "start" if start else "change",
            "label": label,
            "when": when,
            "undone": [menu_label(p) for p in undone if p][-5:],
            "turns": turns,
            "routines": routines,
        }
        self.p.state.mkdir(parents=True, exist_ok=True)
        self.p.note.write_text(json.dumps(note) + "\n")
        self.p.note.chmod(0o644)
        self.p.rolled_back.unlink(missing_ok=True)
        if note["ok"]:
            self._write_undo_marker(n, label)

    def write_menu(self) -> None:
        """bombadil-rollback swapped this root in (a way back, or an undo), so the menu on the EFI partition was
        written by another one. Write it from this one. Here and not in `early`: the desktop waits for that, and it
        is stopped after 30 seconds. Asked again at every start until it has worked."""
        if not self.p.menu_due.is_file():
            return
        # After an undo, until the restart, / is the root that was put away: its menu would start it again.
        if self.run(["findmnt", "-no", "FSROOT", "/"]).stdout.strip() != "/@":
            return
        if self.run(["bombadil-grub-config"]).returncode == 0:
            self.p.menu_due.unlink(missing_ok=True)
        else:
            self.out("The boot menu could not be written again; the next start tries once more.")

    def undone_from(self) -> int | None:
        """The restore point the last undo went back to (launcher.py's marker), or None."""
        try:
            return int(json.loads(self.p.undo_marker.read_text())["snapshot"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _write_undo_marker(self, number: int, label: str) -> None:
        """What launcher.py reads: the next undo starts below this restore point."""
        path = self.p.undo_marker
        try:
            # As the person, whose folder this is: a link planted there cannot make root write somewhere else.
            owner = self.p.home.stat()
            before = os.geteuid(), os.getegid()
            os.setegid(owner.st_gid)
            os.seteuid(owner.st_uid)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                # "owed": only the system went back, so "undo" can still put back the files of that turn and of
                # those after it.
                marker = {"snapshot": number, "what": label, "boot": None, "t": self.now(), "owed": number}
                try:
                    done = put_back_already(json.loads(path.read_text()), number)
                except (OSError, ValueError):
                    done = []
                if done:
                    marker["filed"] = done
                beside = path.with_name(f".{path.name}.way-back")     # whole or not at all, as launcher.py does
                beside.write_text(json.dumps(marker))
                os.replace(beside, path)
            finally:
                os.seteuid(before[0])
                os.setegid(before[1])
        except OSError:
            pass

    # -- the watch -----------------------------------------------------------------------------------

    def as_user(self, *argv: str, env: dict | None = None) -> subprocess.CompletedProcess:
        pairs = [f"{k}={v}" for k, v in {"XDG_RUNTIME_DIR": f"/run/user/{UID}",
                                          "HOME": str(self.p.home), **(env or {})}.items()]
        return self.run(["runuser", "-u", USER, "--", "env", *pairs, "timeout", "10", *argv])

    def hyprland_signature(self) -> str:
        """The instance that is running (a crashed one leaves its folder behind)."""
        base = self.p.root / f"run/user/{UID}/hypr"
        for folder in sorted(base.glob("*"), key=_mtime, reverse=True):
            lock = _read(folder / "hyprland.lock").split()
            pid = lock[0] if lock else ""
            if pid.isdigit() and (self.p.root / f"proc/{pid}").exists() and (folder / ".socket.sock").exists():
                return folder.name
        return ""

    def look(self) -> tuple[str, str]:
        """("up" | "no-screen" | "no", the bar's process): the desktop is up when Hyprland runs, the bar has
        a surface on a screen and agentd answers."""
        no = ("no", "")
        sig = self.hyprland_signature()
        if not sig:
            return no
        hy = {"HYPRLAND_INSTANCE_SIGNATURE": sig}
        monitors = self.as_user("hyprctl", "-j", "monitors", env=hy)
        layers = self.as_user("hyprctl", "-j", "layers", env=hy)
        status = self.as_user("bombadil", "status")
        pid = self.as_user("systemctl", "--user", "show", "-p", "MainPID", "--value", "bombadil-shell").stdout.strip()
        if status.returncode != 0 or '"status"' not in status.stdout or not pid.isdigit() or pid == "0":
            return no
        try:
            screens = json.loads(monitors.stdout)
            surfaces = json.loads(layers.stdout)
        except ValueError:
            return no
        if not screens:
            return "no-screen", pid
        if _has_bar(surfaces):
            return "up", pid
        return no

    def uptime_seconds(self) -> float:
        try:
            return float(_read(self.p.uptime).split()[0])
        except (IndexError, ValueError):
            return float(FORGIVE_SECONDS)   # unknown: this start counts

    def forgive(self) -> None:
        """The computer is being shut down on purpose before the desktop could have come up: this start
        does not count. GRUB already raised the count, so it goes back one step. A start that went back to a
        restore point begins the count again: the system it put in has not failed yet, and the count may have
        jumped to get there (a kernel that was gone)."""
        if self.uptime_seconds() >= FORGIVE_SECONDS or not self.p.grubenv.is_file():
            return
        back = {"1": "0", "2": "1", "3": "2", "4": "3"}
        now = (self.read_env() or {}).get(TRY, "")
        if now in back:
            went_back = any(w.startswith("bombadil.rollback=") for w in _read(self.p.cmdline).split())
            self.write_env({TRY: "0" if went_back else back[now]})

    def watch(self, wait: float = WAIT_SECONDS) -> bool:
        """Wait for the desktop. True once the start is marked good."""
        if not self.installed():
            return False
        self.ensure_env()

        def stopped(*_):
            self.forgive()
            sys.exit(0)

        previous = signal.signal(signal.SIGTERM, stopped)
        try:
            self.write_menu()     # whether or not the desktop comes up, and with recovery off too
            if not self.enabled():
                self.off()
                return False
            if not self.desktop_expected():
                self.write_env({TRY: "0"})
                return False
            deadline = self.clock() + wait
            since: tuple[float, str, str] | None = None   # (first seen, the bar's process, what was seen)
            while self.clock() < deadline:
                state, pid = self.look()
                if state == "no":
                    since = None
                elif since is None or since[1] != pid or since[2] != state:
                    since = (self.clock(), pid, state)
                elif self.clock() - since[0] >= (STABLE_SECONDS if state == "up" else NO_SCREEN_STABLE_SECONDS):
                    self.p.untried.unlink(missing_ok=True)
                    if SAFE in _read(self.p.cmdline).split():
                        # Not a failed start, and not one to go back to: the usual start may be what is broken.
                        self.write_env({TRY: "0"})
                        self.out("Bombadil started with safe graphics: the last start that worked stays as it was.")
                        return False
                    self.mark_good()
                    self.out("Bombadil started: this start is marked good.")
                    return True
                self.sleep(3)
            self.out("The desktop did not come up; this start is not marked good.")
            return False
        finally:
            signal.signal(signal.SIGTERM, previous)

    def status(self) -> dict:
        return {"installed": self.installed(), "enabled": self.enabled(), "armed": self.p.armed.is_file(),
                **{k: v for k, v in (self.read_env() or {}).items() if k.startswith("bombadil_")}}


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _has_bar(surfaces) -> bool:
    """Is there a layer surface of the bar in `hyprctl -j layers`?"""
    if not isinstance(surfaces, dict):
        return False
    return any(layer.get("namespace") == "bombadil-bar"
               for monitor in surfaces.values()
               for level in (monitor.get("levels") or {}).values()
               for layer in level)


def turn_number(description: str) -> int | None:
    """'turn:12: install docker' -> 12."""
    m = re.match(r"turn:(\d+):", description)
    return int(m[1]) if m else None


def row_of(point: dict, rows: dict[int, dict]) -> dict | None:
    """The turns.jsonl row of a restore point, when there is one. A refresh numbers the restore points from one
    again but not the turns, so a row that names another turn than the point does is not its row."""
    row = rows.get(point["number"])
    if row is not None and isinstance(row.get("n"), int) and row["n"] != turn_number(point["description"]):
        return None
    return row


def _changed(row: dict | None) -> bool:
    """Did this turn change the system? A routine's own command counts whatever the narrator made of it: it can be
    a script that says nothing of what it does."""
    if row is None:
        return True
    return bool(row.get("changed", True) or row.get("undo")
                or (row.get("routine") and row.get("provider") == "shell"))


def _epoch(date: str) -> float | None:
    """snapper's date, which is this machine's time, as seconds."""
    try:
        return datetime.fromisoformat(date.strip()).timestamp()
    except ValueError:
        return None


def menu_label(description: str) -> str:
    """A restore point's words for the boot menu: without "turn:", plain ASCII (the firmware's font), and
    nothing GRUB or the grubenv block treats specially."""
    text = re.sub(r"^turn(:\d+)?:\s*", "", str(description).strip())
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()   # é is e, not nothing
    text = re.sub(r"[\\\"'$`{}#=\x00-\x1f]", "", text)
    text = " ".join(text.split())
    return text[:LABEL_CHARS].rstrip() or "the last change"


def day_and_time(date: str) -> str:
    """snapper's date ("2026-12-24 18:02:11") as the menu says it: "24 Dec 18:02"."""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%a %d %b %Y %I:%M:%S %p %Z", "%a %b %d %H:%M:%S %Y"):
        try:
            return datetime.strptime(date.strip(), fmt).strftime("%-d %b %H:%M")  # noqa: DTZ007  (local time, as shown)
        except ValueError:
            continue
    return ""


def day_and_time_of(seconds: float) -> str:
    return datetime.fromtimestamp(seconds).strftime("%-d %b %H:%M")  # noqa: DTZ006  (the person's own clock)


def note_line(note: dict) -> str:
    """The sentence the person reads after a way back."""
    start = "Bombadil did not start, so it" if note.get("auto") else "Bombadil"
    if not note.get("ok"):
        return (f"{'Bombadil did not start, and going' if note.get('auto') else 'Going'} back to an earlier state "
                "did not work. Your files are as they were.")
    if note.get("kind") == "change" and note.get("label"):
        where = f"went back to before “{note['label']}”"
    elif note.get("when"):
        where = f"went back to how it was when it last started, {note['when']}"
    else:
        where = "went back to how it was when it last started"
    return f"{start} {where}. Your files stayed as they are."


COMMANDS = ("early", "watch", "note", "on", "off", "status")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in COMMANDS:
        print(f"usage: bombadil-boot {' | '.join(COMMANDS)}", file=sys.stderr)
        return 2
    r = Recovery()
    if args[0] == "status":
        print(json.dumps(r.status(), indent=2))
    elif args[0] == "early":
        r.early()
    elif args[0] == "watch":
        r.watch()
    elif args[0] == "note":
        time.sleep(2)   # snapper makes the folder before it writes what is in it
        if r.enabled():
            r.note()
    elif args[0] == "off":
        r.p.switched_off.parent.mkdir(parents=True, exist_ok=True)
        r.p.switched_off.write_text("bombadil-boot off: no automatic way back until bombadil-boot on.\n")
        r.off()
        print("The automatic way back is off.")
    else:
        r.p.switched_off.unlink(missing_ok=True)
        print("The automatic way back is on again from the next start." if r.enabled()
              else "A config file still says recovery = false.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
