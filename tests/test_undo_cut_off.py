"""Undo, redo and going back when something stops part way: the real launcher, homeundo and helper code, with copies
of a folder standing for restore points of /home.

Putting files back takes a while, and it can be cut off (the daemon dies, the computer loses power, Stop) or go
wrong half way. "redo" still has to reach every file that had moved, and no later line may call undo's own work a
change somebody made."""

import fcntl
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from bombadil import homefiles, homeundo, launcher, paths, recovery, snapshots


class Died(BaseException):
    """The process that asked is gone: nothing after this runs."""


class HomeSnaps(snapshots.Snapshots):
    """snapper's "home" config, with a copy of the folder for each restore point."""

    available = property(lambda self: True)

    def __init__(self, home: Path, kept: Path):
        self.home, self.kept, self.rows = home, kept, []

    def create(self, description, kind="single", pre=None, data=None):
        number = len(self.rows) + 1
        shutil.copytree(self.home, self.kept / str(number) / "snapshot", symlinks=True)
        self.rows.append(snapshots.Snapshot(number, description, time.time(), kind, pre, data))
        return self.rows[-1]

    def list(self, limit=20):
        return list(self.rows)


class Root(snapshots.Snapshots):
    """The system's restore points and bombadil-rollback."""

    available = property(lambda self: True)

    def __init__(self):
        self.rows, self.rolled, self.cancelled, self.kept = [], [], [], ""

    def list(self, limit=20):
        return list(self.rows)

    def rollback(self, number):
        self.rolled.append(number)
        self.kept = f"@.undone-{len(self.rolled)}"
        return True

    def cancel_rollback(self, kept=""):
        self.cancelled.append(kept)
        return True


class Machine:
    def __init__(self, tmp: Path):
        self.home, self.kept, self.tmp = tmp / "home", tmp / "snapshots", tmp
        (self.home / "u").mkdir(parents=True)
        self.boot = "boot-1"
        self.root, self.copies = Root(), HomeSnaps(self.home, self.kept)
        self.files = homeundo.HomeUndo(snaps=self.copies, runner=self._run, home=self.home,
                                       brain=lambda *a, **k: {"paths": [], "covered": True})
        self.after_put = None       # called when a putting back has run
        self.die_at_write = None    # the helper stops before writing its nth file
        self.writes = 0

    def _run(self, cmd, **kw):
        if cmd[:3] != ["sudo", "-n", homeundo.HELPER]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        command, a, b = cmd[3], int(cmd[4]), int(cmd[5])
        asked = json.loads(kw.get("input") or "{}")
        if command == "changes":
            out = homefiles.changes(a, b, self.home, self.kept, whole="--whole" in cmd)
        else:
            out = homefiles.put(a, b, asked.get("paths"), asked.get("leave") or (), self.home, self.kept,
                                since=asked.get("since"), redo=asked.get("redo") is True)
            if self.after_put:
                self.after_put()
        return subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")

    # -- what happens on it --

    def write(self, rel: str, text: str) -> None:
        path = self.home / "u" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def read(self, rel: str) -> str | None:
        path = self.home / "u" / rel
        return path.read_text() if path.exists() else None

    def launcher(self) -> launcher.Launcher:
        """A daemon that has just started: all it knows is in the state folder."""
        return launcher.Launcher(snaps=self.root, files=self.files)

    def turn(self, number: int, what: str, work, point: int | None = None, ends: bool = True) -> None:
        """A turn on system restore point `point` (its own when None): a copy, what it does, another copy."""
        self.launcher().clear_undo()
        if point is None:
            point = number
            self.root.rows.append(snapshots.Snapshot(point, f"turn:{number}: {what}", time.time() - 1))
        pre = self.files.before(number, point, f"turn:{number}: {what}")
        work()
        if ends:
            self.files.after(pre, f"turn:{number}: {what}")
            snapshots.note_end(point, time.time())      # as agentd does when a turn is over

    def say(self, word: str) -> str:
        return self.launcher().run(launcher.Action(word))[1]

    def cut_off(self, word: str) -> None:
        """The daemon dies when the helper has done its work (its unit lets the helper finish)."""
        def die():
            self.after_put = None
            raise Died

        self.after_put = die
        with pytest.raises(Died):
            self.say(word)

    def marker(self) -> dict:
        return json.loads((paths.state_dir() / "undo.json").read_text())

    def way_back(self, point: int, what: str) -> None:
        """What `bombadil-boot early` writes after the initramfs went back to restore point `point`."""
        where = recovery.Paths(root=self.tmp / "disk", env={})
        where.home = self.tmp
        where.undo_marker = paths.state_dir() / "undo.json"
        recovery.Recovery(paths=where)._write_undo_marker(point, what)
        self.boot = "boot-9"


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.delenv("BOMBADIL_STATE", raising=False)
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    machine = Machine(tmp_path)
    monkeypatch.setattr(launcher, "_boot_id", lambda: machine.boot)
    return machine


def rewrite_report(pc):
    pc.write("Documents/report.txt", "before")
    pc.turn(1, "rewrite my report", lambda: (pc.write("Documents/report.txt", "the turn's long rewrite"),
                                             pc.write("Documents/notes.txt", "made by the turn")))


def the_turns(pc):
    return pc.read("Documents/report.txt"), pc.read("Documents/notes.txt")


AFTER, BEFORE = ("the turn's long rewrite", "made by the turn"), ("before", None)


def test_redo_reaches_what_an_undo_that_was_cut_off_had_put_back(pc):
    rewrite_report(pc)
    pc.cut_off("undo")
    assert the_turns(pc) == BEFORE
    text = pc.say("redo")
    assert the_turns(pc) == AFTER, text
    assert text.startswith("Redone: ") and "Nothing changes at restart now." in text and pc.root.cancelled
    assert pc.say("redo") == "Nothing to redo."


def test_redo_after_a_power_cut_in_the_middle_of_an_undo_brings_back_what_had_gone(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.turn(1, "rewrite both", lambda: (pc.write("a.txt", "a after"), pc.write("b.txt", "b after")))
    write = homefiles._Put.write

    def only_one(run, rel, removed):
        pc.writes += 1
        if pc.writes == 2:
            raise Died
        write(run, rel, removed)

    monkeypatch.setattr(homefiles._Put, "write", only_one)
    with pytest.raises(Died):
        pc.say("undo")
    monkeypatch.setattr(homefiles._Put, "write", write)
    assert sorted((pc.read("a.txt"), pc.read("b.txt"))) == ["a before", "b after"]
    pc.boot = "boot-2"      # the computer came back up, on the root the undo had chosen
    text = pc.say("redo")
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a after", "b after"), text
    assert "The system stays as the undo left it." in text and "changed since" not in text


def test_redo_after_an_undo_that_was_cut_off_before_it_touched_a_file_leaves_them_as_the_turn_did(pc, monkeypatch):
    rewrite_report(pc)

    def die(*args, **kwargs):
        raise Died

    monkeypatch.setattr(homefiles, "put", die)
    with pytest.raises(Died):
        pc.say("undo")
    monkeypatch.undo()
    monkeypatch.setenv("HOME", str(pc.tmp))
    monkeypatch.setenv("XDG_STATE_HOME", str(pc.tmp / "state"))
    monkeypatch.setattr(launcher, "_boot_id", lambda: pc.boot)
    text = pc.say("redo")
    assert the_turns(pc) == AFTER and text == "Redone: “rewrite my report” stays. Nothing changes at restart now."


def test_undo_again_after_one_that_finished_unheard_says_so_and_goes_no_further(pc):
    pc.write("good.txt", "old")
    pc.turn(1, "a good change", lambda: pc.write("good.txt", "good"))
    pc.write("Documents/report.txt", "before")
    pc.turn(2, "rewrite my report", lambda: pc.write("Documents/report.txt", "rewritten"))
    pc.cut_off("undo")
    text = pc.say("undo")
    assert text.startswith("The files of “rewrite my report” are as they were before it: the undo that was cut off "
                           "got that far.")
    assert pc.read("good.txt") == "good" and pc.root.rolled == [2]      # the older turn was not touched
    pc.say("redo")
    assert pc.read("Documents/report.txt") == "rewritten" and pc.read("good.txt") == "good"


def test_redo_reaches_everything_when_undo_again_finished_a_cut_off_one(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.turn(1, "rewrite both", lambda: (pc.write("a.txt", "a after"), pc.write("b.txt", "b after")))
    write = homefiles._Put.write

    def only_one(run, rel, removed):
        pc.writes += 1
        if pc.writes == 2:
            raise Died
        write(run, rel, removed)

    monkeypatch.setattr(homefiles._Put, "write", only_one)
    with pytest.raises(Died):
        pc.say("undo")
    monkeypatch.setattr(homefiles._Put, "write", write)
    pc.say("undo")
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a before", "b before")
    pc.say("redo")
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a after", "b after")


def helper_stops_part_way(pc, monkeypatch, after: int):
    """The helper is killed when it has written `after` files; the daemon hears that it failed."""
    write, run = homefiles._Put.write, pc._run
    state = {"written": 0, "on": True}

    def some(put, rel, removed):
        if state["on"]:
            state["written"] += 1
            if state["written"] > after:
                raise RuntimeError("killed")
        write(put, rel, removed)

    def runner(cmd, **kw):
        try:
            return run(cmd, **kw)
        except RuntimeError:
            state["on"] = False
            raise subprocess.CalledProcessError(1, cmd, stderr="bombadil-home-files: stopped\n") from None

    monkeypatch.setattr(homefiles._Put, "write", some)
    pc.files._run = runner


def test_redo_reaches_what_a_helper_that_failed_part_way_had_put_back(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.turn(1, "rewrite both", lambda: (pc.write("a.txt", "a after"), pc.write("b.txt", "b after")))
    helper_stops_part_way(pc, monkeypatch, after=1)
    text = pc.say("undo")
    assert "Not all of your files were put back: bombadil-home-files: stopped." in text, text
    assert sorted((pc.read("a.txt"), pc.read("b.txt"))) == ["a before", "b after"]
    pc.say("redo")
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a after", "b after")


def test_a_later_step_back_that_stops_part_way_can_be_redone_too(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.write("c.txt", "c before")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a after"))
    pc.say("undo")      # the restart is now waited for
    pc.turn(2, "second", lambda: (pc.write("b.txt", "b after"), pc.write("c.txt", "c after")))

    helper_stops_part_way(pc, monkeypatch, after=1)
    text = pc.say("undo")
    assert text.startswith("Putting back the files of “second” did not finish; say undo to try again."), text
    assert sorted((pc.read("b.txt"), pc.read("c.txt"))) == ["b before", "c after"]
    pc.say("redo")
    assert (pc.read("a.txt"), pc.read("b.txt"), pc.read("c.txt")) == ("a before", "b after", "c after")


def test_a_later_step_back_that_fails_before_it_moves_anything_leaves_redo_as_it_was(pc):
    pc.write("a.txt", "a before")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a after"))
    pc.say("undo")
    pc.turn(2, "second", lambda: pc.write("b.txt", "made"))
    run = pc._run

    def no_put(cmd, **kw):
        if cmd[3:4] == ["put"]:
            raise subprocess.CalledProcessError(1, cmd, stderr="not allowed\n")
        return run(cmd, **kw)

    pc.files._run = no_put
    text = pc.say("undo")
    assert text.startswith("Nothing of “second” was put back; say undo to try again."), text
    pc.files._run = run
    pc.say("redo")
    assert pc.read("a.txt") == "a after" and pc.read("b.txt") == "made"


def test_redo_goes_through_two_turns_of_one_restore_point_in_order(pc):
    pc.write("a.txt", "zero")
    pc.turn(1, "Update", lambda: pc.write("a.txt", "one"))
    pc.turn(2, "Update", lambda: pc.write("a.txt", "two"), point=1)
    done = []
    pc.after_put = lambda: done.append(1) if len(done) < 1 else (_ for _ in ()).throw(Died())
    with pytest.raises(Died):
        pc.say("undo")
    pc.after_put = None
    assert pc.read("a.txt") == "zero"
    text = pc.say("redo")
    assert pc.read("a.txt") == "two", text
    assert "changed since" not in text


def test_redo_after_a_cut_off_undo_puts_a_renamed_folder_back_where_the_turn_had_it(pc):
    pc.write("Documents/ledger/may.txt", "may")
    pc.write("Documents/ledger/june.txt", "june")

    def work():
        (pc.home / "u/Documents/ledger").rename(pc.home / "u/Documents/accounts")
        pc.write("Documents/accounts/june.txt", "june, checked")

    pc.turn(1, "rename my ledger", work)
    pc.cut_off("undo")
    assert pc.read("Documents/ledger/june.txt") == "june" and pc.read("Documents/accounts/may.txt") is None
    text = pc.say("redo")
    assert pc.read("Documents/accounts/june.txt") == "june, checked" and pc.read("Documents/accounts/may.txt") == "may"
    assert pc.read("Documents/ledger/may.txt") is None and "changed since" not in text, text


def test_redo_after_a_cut_off_undo_leaves_what_you_wrote_during_the_turn(pc):
    pc.write("a.txt", "before")

    def work():
        pc.write("a.txt", "the turn's")
        pc.write("mine.txt", "written by me meanwhile")

    pc.files._brain = lambda op, **args: {"paths": ["/home/u/mine.txt"], "covered": True}
    pc.turn(1, "tidy", work)
    pc.cut_off("undo")
    assert pc.read("mine.txt") == "written by me meanwhile"
    (pc.home / "u/mine.txt").unlink()       # and then thrown away by me
    pc.say("redo")
    assert pc.read("a.txt") == "the turn's" and pc.read("mine.txt") is None


def test_a_redo_that_was_cut_off_still_says_that_nothing_changes_at_restart(pc):
    rewrite_report(pc)
    pc.say("undo")
    pc.cut_off("redo")
    text = pc.say("redo")
    assert the_turns(pc) == AFTER
    assert "Nothing changes at restart now." in text and "The system stays as the undo left it." not in text
    assert len(pc.root.cancelled) == 1


def two_turns_undone(pc):
    pc.write("a.txt", "v0")
    pc.turn(1, "leave the others alone", lambda: pc.write("z.txt", "z"))
    pc.turn(2, "first edit", lambda: (pc.write("a.txt", "v1"), pc.write("c.txt", "c")))
    pc.turn(3, "second edit", lambda: (pc.write("a.txt", "v2"), pc.write("c.txt", "c, again")))
    pc.say("undo")
    pc.say("undo")
    assert (pc.read("a.txt"), pc.read("c.txt")) == ("v0", None)


def test_after_a_way_back_undo_does_not_call_its_own_work_a_change(pc):
    two_turns_undone(pc)
    pc.way_back(1, "leave the others alone")
    assert pc.marker()["filed"] == [2, 3] and pc.marker()["owed"] == 1
    text = pc.say("undo")
    assert pc.read("z.txt") is None and "changed since" not in text, text


def test_after_going_back_by_number_undo_does_not_call_its_own_work_a_change(pc):
    two_turns_undone(pc)
    pc.launcher().go_back(1)
    assert pc.marker()["filed"] == [2, 3]
    text = pc.say("undo")
    assert pc.read("z.txt") is None and "changed since" not in text, text


def test_what_a_marker_has_put_back_is_what_a_new_one_keeps():
    kept = recovery.put_back_already
    assert kept({"snapshot": 5, "covered": 8, "filed": [11], "asked": [7], "owed": 6}, 5) == [5, 8, 11]
    assert kept({"snapshot": 5}, 5) == [5] and kept({"snapshot": 5, "owed": 5}, 3) == []
    assert kept({"snapshot": 2, "covered": 4}, 4) == [4]
    for broken in (None, {}, {"snapshot": "x"}, {"snapshot": 1, "filed": 3}):
        assert kept(broken, 1) == []


def test_undo_says_that_the_files_of_a_turn_that_never_ended_stay(pc):
    pc.write("good.txt", "old")
    pc.turn(1, "a good change", lambda: pc.write("good.txt", "good"))
    pc.turn(2, "the one that broke the start", lambda: pc.write("other.txt", "half done"), ends=False)
    pc.way_back(2, "the one that broke the start")
    text = pc.say("undo")
    assert pc.read("good.txt") == "old" and pc.read("other.txt") == "half done"
    assert ("What “the one that broke the start” changed in your files stays: no restore point was taken when it "
            "ended.") in text, text


def test_only_one_putting_back_runs_at_a_time(pc):
    rewrite_report(pc)
    done = threading.Event()
    lock = os.open(pc.home, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)      # a run that the daemon which asked for it did not outlive
        other = threading.Thread(target=lambda: (homefiles.put(1, 2, home=pc.home, snapshots=pc.kept), done.set()))
        other.start()
        assert not done.wait(0.3) and the_turns(pc) == AFTER
    finally:
        os.close(lock)
    other.join(10)
    assert done.is_set() and the_turns(pc) == BEFORE


def cut_off_before_a_file_is_written(pc, monkeypatch, word: str) -> None:
    write = homefiles._Put.write

    def die(run, rel, removed):
        raise Died

    monkeypatch.setattr(homefiles._Put, "write", die)
    with pytest.raises(Died):
        pc.say(word)
    monkeypatch.setattr(homefiles._Put, "write", write)


def test_undo_again_after_a_cut_off_one_goes_no_further_even_when_a_file_stays(pc):
    pc.write("good.txt", "old")
    pc.turn(1, "a good change", lambda: pc.write("good.txt", "good"))
    pc.write("Documents/report.txt", "before")

    def work():
        pc.write("Documents/report.txt", "rewritten")
        pc.write("mine.txt", "written by me meanwhile")

    pc.files._brain = lambda op, **args: {"paths": ["/home/u/mine.txt"], "covered": True}
    pc.turn(2, "rewrite my report", work)
    pc.cut_off("undo")
    text = pc.say("undo")
    assert text.startswith("The undo of “rewrite my report” that was cut off had got as far as it could."), text
    assert "Left mine.txt alone: you or an app wrote it meanwhile." in text and pc.root.rolled == [2]
    pc.say("redo")
    assert pc.read("Documents/report.txt") == "rewritten" and pc.read("good.txt") == "good"


def test_a_helper_that_took_too_long_is_still_reached_by_redo(pc):
    rewrite_report(pc)
    run, late = pc._run, []

    def too_long(cmd, **kw):
        if cmd[3:4] == ["put"] and not late:
            late.append((cmd, kw))
            raise subprocess.TimeoutExpired(cmd, 1)
        return run(cmd, **kw)

    pc.files._run = too_long
    text = pc.say("undo")
    assert "Not all of your files were put back: it took too long." in text, text
    assert json.loads((paths.state_dir() / "redo.json").read_text())["cut"]
    pc.files._run = run
    run(late[0][0], **late[0][1])       # the helper, which went on, finishes
    assert the_turns(pc) == BEFORE
    pc.say("redo")
    assert the_turns(pc) == AFTER


def test_redo_after_a_cut_off_undo_brings_back_what_a_new_folder_held(pc):
    def work():
        pc.write("Apps/tasks/main.qml", "app")
        pc.write("Apps/tasks/data/tasks.db", "made by the turn")
        pc.write("project/index.js", "code")
        pc.write("project/node_modules/dep/index.js", "dependency")

    pc.turn(1, "make me an app", work)
    pc.cut_off("undo")
    assert pc.read("Apps/tasks/data/tasks.db") is None and pc.read("project/node_modules/dep/index.js") is None
    pc.say("redo")
    assert pc.read("Apps/tasks/data/tasks.db") == "made by the turn"
    assert pc.read("project/node_modules/dep/index.js") == "dependency" and pc.read("Apps/tasks/main.qml") == "app"


def test_undo_takes_back_what_a_cut_off_redo_brought_back_after_the_restart(pc):
    pc.write("a.txt", "a0")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a1"))
    pc.turn(2, "second", lambda: pc.write("a.txt", "a2"))
    pc.say("undo")
    pc.boot = "boot-2"
    pc.cut_off("redo")
    assert pc.read("a.txt") == "a2"
    pc.say("redo")
    text = pc.say("undo")
    assert pc.read("a.txt") == "a1" and "changed since" not in text, text


def test_after_a_way_back_what_redo_brings_back_can_be_undone(pc):
    pc.write("z.txt", "z0")
    pc.write("a.txt", "v0")
    pc.turn(1, "one", lambda: pc.write("z.txt", "z1"))
    pc.turn(2, "two", lambda: pc.write("a.txt", "v1"))
    pc.say("undo")
    pc.way_back(1, "one")
    pc.say("redo")
    assert pc.read("a.txt") == "v1" and pc.marker().get("filed", []) == []
    pc.say("undo")
    assert pc.read("a.txt") == "v0"


def test_a_cut_off_undo_that_left_a_program_holding_a_file_is_said_to_be_unfinished(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.turn(1, "rewrite both", lambda: (pc.write("a.txt", "a after"), pc.write("b.txt", "b after")))
    write = homefiles._Put.write

    def only_one(run, rel, removed):
        pc.writes += 1
        if pc.writes == 2:
            raise Died
        write(run, rel, removed)

    monkeypatch.setattr(homefiles._Put, "write", only_one)
    with pytest.raises(Died):
        pc.say("undo")
    monkeypatch.setattr(homefiles._Put, "write", write)
    held = next(name for name in ("a.txt", "b.txt") if pc.read(name).endswith("after"))
    there = (pc.home / "u" / held).stat()
    monkeypatch.setattr(homefiles, "_being_written", lambda: {(there.st_dev, there.st_ino)})
    text = pc.say("undo")
    assert text.startswith("Putting back the files of “rewrite both” is not finished; close the program and say "
                           "undo again."), text


def test_a_later_step_back_cut_off_before_a_file_moved_is_still_the_last_undo(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a after"))
    pc.say("undo")
    pc.turn(2, "second", lambda: pc.write("b.txt", "b after"))
    cut_off_before_a_file_is_written(pc, monkeypatch, "undo")
    assert pc.say("redo") == "Redone: “second” stays."
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a before", "b after") and not pc.root.cancelled


def test_a_redo_of_a_cut_off_step_back_never_reaches_the_undo_before_it(pc):
    pc.write("a.txt", "a before")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a after"))
    pc.say("undo")
    pc.turn(2, "second", lambda: pc.write("b.txt", "made"))
    pc.cut_off("undo")
    pc.cut_off("redo")
    text = pc.say("redo")
    assert text == "Redone: “second” stays.", text
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a before", "made") and not pc.root.cancelled


def test_a_redo_that_brings_nothing_back_leaves_undo_where_it_was(pc):
    pc.write("a.txt", "a0")
    pc.write("b.txt", "b0")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a1"))
    pc.turn(2, "second", lambda: pc.write("b.txt", "b1"))
    pc.say("undo")
    pc.boot = "boot-2"
    pc.write("b.txt", "mine")
    marker = pc.marker()
    assert pc.say("redo").startswith("Nothing was redone.")
    assert pc.marker() == marker and pc.launcher().undoes() == 1
    text = pc.say("undo")
    assert pc.read("a.txt") == "a0" and "b.txt" not in text, text


def test_a_redo_the_helper_cannot_run_for_does_not_hold_undo_on_that_turn(pc):
    pc.write("a.txt", "a0")
    pc.write("b.txt", "b0")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a1"))
    pc.turn(2, "second", lambda: pc.write("b.txt", "b1"))
    pc.say("undo")
    pc.boot = "boot-2"
    run, marker = pc._run, pc.marker()

    def refused(cmd, **kw):
        raise subprocess.CalledProcessError(1, cmd, stderr="not allowed\n")

    pc.files._run = refused
    assert pc.say("redo").startswith("Could not redo your files")
    assert pc.marker() == marker
    pc.files._run = run
    pc.say("redo")
    assert pc.read("b.txt") == "b1" and pc.marker()["owed"] == 2


def test_a_redo_that_fails_part_way_after_the_restart_can_be_undone_again(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.turn(1, "rewrite both", lambda: (pc.write("a.txt", "a after"), pc.write("b.txt", "b after")))
    pc.say("undo")
    pc.boot = "boot-2"
    helper_stops_part_way(pc, monkeypatch, after=1)
    assert pc.say("redo").startswith("Could not redo your files")
    assert pc.marker()["owed"] == 1
    pc.say("undo")
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a before", "b before")


def two_turns_undone_and_restarted(pc):
    pc.write("a.txt", "a0")
    pc.write("b.txt", "b0")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a1"))
    pc.turn(2, "second", lambda: pc.write("b.txt", "b1"))
    pc.say("undo")
    pc.boot = "boot-2"


@pytest.mark.parametrize("again", [False, True])
def test_a_redo_the_helper_takes_too_long_over_can_still_be_undone(pc, again):
    two_turns_undone_and_restarted(pc)
    run, late = pc.files._run, []

    def too_long(cmd, **kw):
        if cmd[3:4] == ["put"] and not late:
            late.append((cmd, kw))
            raise subprocess.TimeoutExpired(cmd, 900)
        return run(cmd, **kw)

    pc.files._run = too_long
    assert pc.say("redo").startswith("Could not redo your files")
    run(late[0][0], **late[0][1])       # the helper went on
    assert pc.read("b.txt") == "b1"
    if again:
        assert pc.say("redo").startswith("Redone: ")
    text = pc.say("undo")
    assert (pc.read("a.txt"), pc.read("b.txt")) == ("a1", "b0"), text
    assert pc.root.rolled == [2]


def test_a_redo_stopped_part_way_by_a_helper_that_then_answers_nothing_can_still_be_undone(pc, monkeypatch):
    pc.write("a.txt", "a0")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a1"))
    pc.turn(2, "second", lambda: (pc.write("b.txt", "b1"), pc.write("c.txt", "c1")))
    pc.say("undo")
    pc.boot = "boot-2"
    run = pc.files._run
    helper_stops_part_way(pc, monkeypatch, after=1)
    stopped = pc.files._run
    broken = []

    def then_nothing(cmd, **kw):
        if broken:
            raise subprocess.CalledProcessError(1, cmd, stderr="not allowed\n")
        try:
            return stopped(cmd, **kw)
        except subprocess.CalledProcessError:
            broken.append(cmd)
            raise

    pc.files._run = then_nothing
    assert pc.say("redo").startswith("Could not redo your files")
    pc.files._run = run
    pc.say("undo")
    assert (pc.read("a.txt"), pc.read("b.txt"), pc.read("c.txt")) == ("a1", None, None)
    assert pc.root.rolled == [2]


def test_what_you_wrote_during_a_cut_off_turn_does_not_count_as_brought_back(pc):
    pc.write("Documents/report.txt", "before")
    pc.files._brain = lambda op, **args: {"paths": ["/home/u/mine.txt"], "covered": True}
    pc.turn(1, "rewrite my report", lambda: (pc.write("Documents/report.txt", "rewritten"),
                                             pc.write("mine.txt", "written by me meanwhile")))
    pc.cut_off("undo")
    pc.boot = "boot-2"
    run, marker = pc.files._run, pc.marker()

    def no_put(cmd, **kw):
        if cmd[3:4] == ["put"]:
            raise subprocess.CalledProcessError(1, cmd, stderr="not allowed\n")
        return run(cmd, **kw)

    pc.files._run = no_put
    assert pc.say("redo").startswith("Could not redo your files")
    assert pc.marker() == marker


def test_an_undo_asked_of_the_agent_that_stops_part_way_is_not_undone_by_the_next(pc, monkeypatch):
    pc.write("a.txt", "a before")
    pc.write("b.txt", "b before")
    pc.write("c.txt", "c before")
    pc.turn(1, "first", lambda: pc.write("a.txt", "a after"))
    pc.say("undo")
    pc.turn(2, "second", lambda: (pc.write("b.txt", "b after"), pc.write("c.txt", "c after")))
    pc.root.rows.append(snapshots.Snapshot(3, "turn:3: undo that", time.time() - 1))
    pre = pc.files.before(3, 3, "turn:3: undo that")
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", "3")
    helper_stops_part_way(pc, monkeypatch, after=1)
    pc.say("undo")
    pc.files.after(pre, "turn:3: undo that")
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT")
    pc.say("undo")
    assert (pc.read("b.txt"), pc.read("c.txt")) == ("b before", "c before")


def test_undo_of_a_turn_that_never_ended_says_so(pc):
    pc.write("a.txt", "before")
    pc.turn(1, "tidy my notes", lambda: pc.write("a.txt", "half done"), ends=False)
    assert "“tidy my notes” has no record of when it ended" in pc.say("undo")     # asked once first
    text = pc.say("undo")
    assert "What “tidy my notes” changed in your files stays: no restore point was taken when it ended." in text
    assert "stay as they are" not in text and pc.read("a.txt") == "half done"


def test_the_line_says_part_when_part_of_it_did_go_back():
    some = homeundo.Outcome(files=["u/a.txt"], error="no space left", unended=True, turn="Update")
    text = launcher._not_put_back(some)
    assert "Not all of your files were put back: no space left." in text
    assert "Part of what “Update” changed in your files stays" in text
