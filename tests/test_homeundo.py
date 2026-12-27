"""Undo and redo for the user's files: which restore points go with a turn, what the helper is asked, and what the
line says. The copying itself is tests/test_homefiles.py."""

import json
import subprocess
import time
from pathlib import Path

import pytest

from bombadil import homeundo, launcher, paths, snapshots
from bombadil.brain import client as brain_client


@pytest.fixture(autouse=True)
def own_state(tmp_path, monkeypatch):
    """Putting back notes when it ran: in this test's folder, never the real one."""
    monkeypatch.delenv("BOMBADIL_STATE", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT", raising=False)
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-1")
    return tmp_path


class Root(snapshots.Snapshots):
    def __init__(self, n):
        self.n = n
        self.rolled, self.cancelled = [], 0

    available = property(lambda self: True)

    def list(self, limit=20):
        for i in range(1, self.n + 1):
            snapshots.note_end(i, 1000.0 * i + 1)        # as agentd does when a turn is over
        return [snapshots.Snapshot(i, f"turn:{i}: prompt {i}", at=1000.0 * i) for i in range(1, self.n + 1)]

    def rollback(self, number):
        self.rolled.append(number)
        return True

    def cancel_rollback(self, kept=""):
        self.cancelled += 1
        return True


class Files:
    """What homeundo would say: `changed` is restore point number -> the files its turns changed."""

    def __init__(self, changed=None, left=None, error="", changed_files=()):
        self.changed_files = set(changed_files)
        self.changed_by, self.left, self.error = changed or {}, left or {}, error
        self.asked, self.redone, self.marked = [], [], []

    available = True

    def mark(self, root):
        self.marked.append(root)
        return True

    def changed(self, root):
        return root.number in self.changed_files

    def put_back(self, snap, starting=None):
        self.asked.append(snap.number)
        files = [f"u/{f}" for f in self.changed_by.get(snap.number, [])]
        out = homeundo.Outcome(found=snap.number in self.changed_by or snap.number in self.left, files=files,
                               left={f"u/{f}": why for f, why in self.left.get(snap.number, {}).items()},
                               error=self.error)
        out.moved = {f: [snap.number * 10 + 1, snap.number * 10] for f in files}
        return out

    def redo(self, record, cut=()):
        self.redone.append(record)
        return homeundo.Outcome(found=True, files=[p for g in record for p in g["paths"]])


def undo(lx):
    return lx.run(launcher.Action("undo"))


def redo(lx):
    return lx.run(launcher.Action("redo"))


def test_undo_says_which_files_it_put_back(home):
    s, f = Root(2), Files({2: ["Documents/a.txt", "b.txt", "c.txt", "d.txt", "e.txt"]})
    ok, text = undo(launcher.Launcher(snaps=s, files=f))
    assert ok and s.rolled == [2] and f.asked == [2]
    assert text == ("Undone: Documents/a.txt, b.txt, c.txt and 2 more are as they were before “prompt 2”. "
                    "System files follow when you restart.")


def test_undo_says_what_it_left_and_why(home):
    f = Files({1: ["a.txt"]}, left={1: {"notes.md": "changed since"}})
    ok, text = undo(launcher.Launcher(snaps=Root(1), files=f))
    assert ok and text.startswith("Undone: a.txt is as it was before “prompt 1”.")
    assert text.endswith(" Left notes.md alone: changed since.")
    f = Files({1: []}, left={1: {"x.md": "someone else wrote it during the turn"}})
    ok, text = undo(launcher.Launcher(snaps=Root(2), files=Files({2: []}, left={2: {
        "x.md": "someone else wrote it during the turn"}})))
    assert ok and "Left x.md alone: you or an app wrote it meanwhile." in text and "when you restart" in text


def test_undo_of_a_turn_that_changed_no_files_says_that(home):
    _, text = undo(launcher.Launcher(snaps=Root(1), files=Files({1: []})))
    assert text == ("Undone. System files go back to before “prompt 1” when you restart. "
                    "No file of yours needed putting back; projects and apps’ data are never put back.")


def test_without_restore_points_of_home_the_line_is_the_old_one(home):
    _, text = undo(launcher.Launcher(snaps=Root(1), files=Files()))
    assert text == ("Undone. System files go back to before “prompt 1” when you restart. "
                    "Your home folder and apps stay as they are.")


def test_a_failure_to_put_files_back_never_stops_the_system_undo(home):
    f = Files({1: []}, error="sudo: a password is required")
    s = Root(1)
    ok, text = undo(launcher.Launcher(snaps=s, files=f))
    assert ok and s.rolled == [1]
    assert text.endswith("Your files were not put back: sudo: a password is required. Say undo to try again.")


def test_redo_puts_the_files_back_and_cancels_the_waiting_rollback(home):
    s, f = Root(2), Files({2: ["a.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    ok, text = redo(lx)
    assert ok and s.cancelled == 1
    assert text == "Redone: a.txt is as “prompt 2” left it. Nothing changes at restart now."
    assert f.redone == [[{"want": 21, "expect": 20, "paths": ["u/a.txt"]}]]
    assert lx.undo_marker() is None and lx.redone_turns() == [(2, 2000.0)]
    assert redo(lx) == (False, "Nothing to redo.")
    undo(lx)                      # and it can be undone again, from the same place
    assert s.rolled == [2, 2]


def test_redo_after_the_restart_puts_back_files_only(home, monkeypatch):
    s, f = Root(2), Files({2: ["a.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    ok, text = redo(lx)
    assert ok and s.cancelled == 0
    assert text == "Redone: a.txt is as “prompt 2” left it. The system stays as the undo left it."


def test_redo_after_the_restart_with_no_files_says_there_is_nothing(home, monkeypatch):
    lx = launcher.Launcher(snaps=Root(1), files=None)
    undo(lx)
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    assert redo(lx) == (False, "The restart has already applied that undo, so there is nothing to redo.")
    assert redo(lx) == (False, "Nothing to redo.")


def test_redo_without_files_only_cancels_the_rollback(home):
    s = Root(1)
    lx = launcher.Launcher(snaps=s)
    undo(lx)
    ok, text = redo(lx)
    assert ok and s.cancelled == 1 and text == "Redone: “prompt 1” stays. Nothing changes at restart now."


def test_turns_since_a_waiting_undo_have_their_files_put_back_too(home):
    s, f = Root(2), Files({1: ["one.txt"], 2: ["two.txt"], 3: ["three.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)                                   # turn 2
    lx.clear_undo()                            # turn 3 runs before the restart
    s.n = 3
    ok, text = undo(lx)
    assert ok and s.rolled == [2]              # the restart covers turn 3's system changes
    assert text == ("three.txt is as it was before “prompt 3”. Its system changes go when you restart, "
                    "with the rest.")
    assert lx.undone_turns() == [(3, 3000.0)]
    ok, text = undo(lx)
    assert "Already undone" in text and s.rolled == [2]
    undo(lx)                                   # one turn further back
    assert s.rolled == [2, 1] and f.asked == [2, 3, 1]


def test_redo_after_a_files_only_undo_goes_back_to_where_the_undo_before_left_it(home):
    s, f = Root(2), Files({2: ["two.txt"], 3: ["three.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    lx.clear_undo()
    s.n = 3
    undo(lx)
    ok, text = redo(lx)
    assert ok and s.cancelled == 0 and text == "Redone: three.txt is as “prompt 3” left it."
    assert lx.undo_marker()["snapshot"] == 2 and "filed" not in lx.undo_marker()


def test_undo_said_to_the_agent_leaves_its_own_turn_alone(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", "3")        # "undo that" is turn 3
    s, f = Root(3), Files({2: ["a.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    ok, text = undo(lx)
    assert ok and s.rolled == [2] and f.asked == [2] and "“prompt 2”" in text
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT")
    lx.clear_undo()
    ok, text = undo(lx)                                       # still before the restart: nothing newer
    assert s.rolled == [2, 1]


def test_what_went_to_the_trash_is_said_apart_from_what_went_back(home):
    class Trashing(Files):
        def put_back(self, snap, starting=None):
            out = super().put_back(snap, starting)
            out.trashed, out.written = ["u/new.txt"], ["u/a.txt"]
            return out

    lx = launcher.Launcher(snaps=Root(1), files=Trashing({1: ["a.txt", "new.txt"]}))
    _, text = undo(lx)
    assert text == ("Undone: a.txt is as it was before “prompt 1”, and new.txt, which it made, is in the Trash. "
                    "System files follow when you restart.")
    lx = launcher.Launcher(snaps=Root(2), files=Trashing({2: ["new.txt"]}))
    _, text = undo(lx)
    assert text.startswith("new.txt, which “prompt 2” made, is in the Trash. Its system changes go")


def test_a_file_you_wrote_that_is_gone_is_told_as_gone():
    out = homeundo.Outcome(left={"u/a.txt": "someone else wrote it during the turn, and it is gone"})
    assert launcher._not_put_back(out) == " Left a.txt alone: you or an app wrote it meanwhile, and it is gone now."


def test_each_reason_has_its_own_sentence_and_agrees_in_number(home):
    f = Files({1: ["a.txt"]}, left={1: {"b.txt": "changed since", "c.txt": "a program has it open",
                                        "d.txt": "a program has it open"}})
    _, text = undo(launcher.Launcher(snaps=Root(1), files=f))
    assert text.endswith(" Left b.txt alone: changed since. Left c.txt and d.txt alone: a program has them open."
                         " Close the program and say undo again for the rest.")


class Broken(Files):
    """Whose helper fails, until it is told to work."""

    broken = True

    def put_back(self, snap, starting=None):
        out = super().put_back(snap, starting)
        if self.broken:
            out.files, out.moved, out.error = [], {}, "it took too long"
        return out

    def redo(self, record, cut=()):
        out = super().redo(record, cut)
        if self.broken:
            out.files, out.error = [], "it took too long"
        return out


def test_a_redo_that_went_wrong_is_kept_to_be_tried_again(home):
    s, f = Root(2), Broken({2: ["a.txt"]})
    f.broken = False
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    f.broken = True
    ok, text = redo(lx)
    assert not ok and s.cancelled == 1
    assert text == ("Could not redo your files; say redo to try again. Nothing changes at restart now. "
                    "Your files were not put back: it took too long.")
    assert lx.can_redo()
    f.broken = False
    ok, text = redo(lx)
    assert ok and s.cancelled == 1                  # the system part is not cancelled twice
    assert text == "Redone: a.txt is as “prompt 2” left it."
    assert not lx.can_redo()


def test_a_step_back_redone_says_the_system_still_goes_back_to_the_undo_before_it(home):
    s, f = Root(2), Files({1: ["one.txt"], 2: ["two.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    undo(lx)
    ok, text = redo(lx)
    assert ok and text == ("Redone: one.txt is as “prompt 1” left it. The system still goes back to before "
                           "“prompt 2” when you restart.")


def test_repeated_undos_go_one_turn_further_back_each_time(home):
    s = Root(4)
    lx = launcher.Launcher(snaps=s)
    said = [undo(lx)[1] for _ in range(5)]
    assert s.rolled == [4, 3, 2, 1] and said[-1] == "Nothing to undo yet."


def test_redo_names_the_root_the_undo_put_aside(home):
    class Named(Root):
        def rollback(self, number):
            self.kept = "@.undone-x"
            return super().rollback(number)

        def cancel_rollback(self, kept=""):
            self.named = kept
            return super().cancel_rollback()

    s = Named(1)
    lx = launcher.Launcher(snaps=s)
    undo(lx)
    redo(lx)
    assert s.named == "@.undone-x"


def test_redo_says_what_an_undo_stopped_on_the_autopilot_list(home):
    lx = launcher.Launcher(snaps=Root(1))
    undo(lx)
    lx.note_gone(["Morning mail"])
    _, text = redo(lx)
    assert text.endswith(" Still gone from Autopilot: Morning mail. Ask again to set it up.")


def test_a_new_turn_ends_redo_unless_the_undo_still_waits(home, monkeypatch):
    lx = launcher.Launcher(snaps=Root(1))
    undo(lx)
    lx.clear_undo()
    assert lx.can_redo()                            # the restart has not happened: redo can still cancel it
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    lx.clear_undo()
    assert not lx.can_redo() and lx.undo_marker() is None


def test_files_that_could_not_be_put_back_are_tried_again_and_nothing_older_goes_first(home):
    s, f = Root(2), Broken({1: ["one.txt"], 3: ["three.txt"]})
    f.broken = False
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)                                        # turn 2
    lx.clear_undo()
    s.n = 3
    f.broken = True
    ok, text = undo(lx)
    assert ok and text == ("Nothing of “prompt 3” was put back; say undo to try again. "
                           "Your files were not put back: it took too long.")
    assert s.rolled == [2]
    f.broken = False
    ok, text = undo(lx)
    assert text.startswith("three.txt is as it was before “prompt 3”.") and s.rolled == [2]


def test_an_undo_asked_of_the_agent_leaves_what_its_turn_did_after_to_be_undone(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", "3")
    s, f = Root(3), Files({2: ["a.txt"], 3: ["after.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)                                        # "undo that and write it again" is turn 3
    assert f.marked == [3] and lx.undo_marker()["asked"] == [3]
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT")
    ok, text = undo(lx)
    assert ok and text.startswith("after.txt is as it was before “prompt 3”.") and s.rolled == [2]
    undo(lx)                                        # and then one turn further back
    assert s.rolled == [2, 1]


def test_after_the_restart_the_files_of_turns_since_the_undo_go_back_first(home, monkeypatch):
    s, f = Root(2), Files({1: ["one.txt"], 3: ["three.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    lx.clear_undo()
    s.n = 3
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    ok, text = undo(lx)
    assert ok and text == "three.txt is as it was before “prompt 3”." and s.rolled == [2]


def test_a_turn_that_changed_only_files_is_not_skipped_as_empty(home):
    f = Files(changed_files={2})
    lx = launcher.Launcher(snaps=Root(2), files=f)
    lx.skip_restore_point(2, None)
    assert lx.undo_marker() is None                 # undo takes it back
    lx.skip_restore_point(1, None)
    assert lx.undo_marker() is None                 # a newer turn stands: nothing to say
    lx = launcher.Launcher(snaps=Root(1), files=Files())
    lx.skip_restore_point(1, None)
    assert lx.undo_marker()["snapshot"] == 1


def test_redo_after_the_restart_then_undo_takes_back_the_same_turns_files_again(home, monkeypatch):
    s, f = Root(2), Files({1: ["one.txt"], 2: ["two.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    redo(lx)
    ok, text = undo(lx)
    assert ok and text == "two.txt is as it was before “prompt 2”."
    assert s.rolled == [2] and f.asked == [2, 2]        # not turn 1, and the system stays as it is
    ok, text = redo(lx)
    assert ok and f.redone[-1][0]["paths"] == ["u/two.txt"] and s.cancelled == 0
    undo(lx)
    assert f.asked == [2, 2, 2]
    undo(lx)                                            # and only then one turn further back
    assert s.rolled == [2, 1]


def test_a_turn_whose_files_failed_on_its_undo_is_tried_again_and_redo_still_takes_back_all(home):
    s, f = Root(2), Broken({1: ["one.txt"], 2: ["two.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    ok, text = undo(lx)
    assert ok and text.endswith("Your files were not put back: it took too long. Say undo to try again.")
    assert lx.undoes() is None
    f.broken = False
    ok, text = undo(lx)
    assert text.startswith("two.txt is as it was before “prompt 2”.") and s.rolled == [2]
    ok, text = redo(lx)                                 # the whole of it: the system too
    assert ok and s.cancelled == 1 and lx.undo_marker() is None
    assert f.redone == [[{"want": 21, "expect": 20, "paths": ["u/two.txt"]}]]


class Held(Files):
    """A program has books.db open until it lets go."""

    held = True

    def put_back(self, snap, starting=None):
        out = super().put_back(snap, starting)
        if self.held and snap.number == 2:
            out.left["u/books.db"] = "a program has it open"
        return out


def test_a_file_a_program_held_is_put_back_by_the_next_undo_once_it_lets_go(home):
    s, f = Root(2), Held({1: ["one.txt"], 2: ["two.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    ok, text = undo(lx)
    assert ok and text.endswith("Close the program and say undo again for the rest.")
    f.held = False
    ok, text = undo(lx)
    assert text.startswith("two.txt is as it was before “prompt 2”. Its system changes go when you restart")
    assert s.rolled == [2]
    undo(lx)
    assert s.rolled == [2, 1]


def test_a_file_held_all_along_does_not_stop_undo_going_further_back(home):
    s, f = Root(2), Held({1: ["one.txt"], 2: []})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    ok, text = undo(lx)
    assert ok and text == ("Nothing of “prompt 2” was put back; say undo again to go further back. "
                           "Left books.db alone: a program has it open.")
    assert s.rolled == [2]
    undo(lx)
    assert s.rolled == [2, 1]


def test_after_going_back_to_a_number_undo_still_reaches_that_turns_files(home, monkeypatch):
    s, f = Root(3), Files({1: ["one.txt"], 2: ["two.txt"], 3: ["three.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    ok, text = lx.go_back(2)          # turn 3 ran since: said first, and nothing is rolled back
    assert not ok and "“prompt 3”" in text and s.rolled == []
    lx.go_back(2)
    assert lx.undoes() is None
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    said = [undo(lx)[1] for _ in range(3)]
    assert [t.split(" is ")[0] for t in said[:2]] == ["three.txt", "two.txt"]
    assert f.asked == [3, 2, 1] and s.rolled == [2, 1]


def test_the_away_card_offers_no_undo_while_a_turn_since_the_last_one_comes_first(home):
    s, f = Root(2), Files({2: ["two.txt"], 3: ["three.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    assert lx.undoes() == 2
    undo(lx)
    lx.clear_undo()
    s.n = 3
    lx._write_marker({**lx.undo_marker(), "boot": "an earlier one"})
    assert lx.undoes() is None


def test_an_undone_update_is_named_plainly(home):
    class Updated(Root):
        def list(self, limit=20):
            snapshots.note_end(1, 1001.0)
            return [snapshots.Snapshot(1, "turn:1: Update", at=1000.0)]

    _, text = undo(launcher.Launcher(snaps=Updated(1), files=Files({1: ["a.txt"]})))
    assert text == "The update is undone when you restart, programs included. a.txt is as it was before the update."


# -- the restore points of /home, and the helper --------------------------------------------------------------

class Home(snapshots.Snapshots):
    def __init__(self, rows):
        self.rows, self.made = rows, []

    available = property(lambda self: True)

    def list(self, limit=20):
        return self.rows

    def create(self, description, kind="single", pre=None, data=None):
        self.made.append((description, kind, pre, data))
        return snapshots.Snapshot(len(self.made), description, kind=kind, pre=pre, data=data)


def pair(n, root, at=1000.0, post=True):
    rows = [snapshots.Snapshot(n, "turn", at=at, kind="pre", data={"bombadil_root": str(root)})]
    if post:
        rows.append(snapshots.Snapshot(n + 1, "turn", at=at + 30, kind="post", pre=n))
    return rows


class Helper:
    """subprocess.run for `sudo -n bombadil-home-files put WANT EXPECT`, and for `changes PRE POST`, which says
    `differ`."""

    def __init__(self, reports=None, fail=None, differ=()):
        self.calls, self.reports, self.fail, self.differ = [], reports or {}, fail, list(differ)

    def __call__(self, cmd, **kw):
        assert cmd[:3] == ["sudo", "-n", homeundo.HELPER] and cmd[3] in ("put", "changes")
        if cmd[3] == "changes":
            if self.fail:
                raise self.fail
            return subprocess.CompletedProcess(cmd, 0, json.dumps(self.differ), "")
        want, expect = int(cmd[4]), int(cmd[5])
        self.calls.append((want, expect, json.loads(kw["input"])))
        if self.fail:
            raise self.fail
        report = self.reports.get((want, expect), {"written": [], "removed": [], "files": [], "left": {},
                                                  "failed": {}})
        return subprocess.CompletedProcess(cmd, 0, json.dumps(report), "")


def nobody(op, **args):
    return {"paths": [], "covered": True}


def made(*paths):
    return {"written": list(paths), "removed": [], "files": list(paths), "left": {}, "failed": {}}


def asked_at(made):
    """The moment a restore point was asked for, which is taken off so the rest compares."""
    at = float(made[3].pop("bombadil_at"))
    assert abs(time.time() - at) < 60
    return at


def test_a_turn_gets_a_pre_and_a_post_marked_with_its_system_restore_point():
    s = Home([])
    u = homeundo.HomeUndo(snaps=s)
    pre = u.before(7, 41, "turn:7: tidy")
    u.after(pre, "turn:7: tidy")
    asked_at(s.made[0])
    assert s.made == [("turn:7: tidy", "pre", None, {"bombadil_root": 41, "turn": 7}),
                      ("turn:7: tidy", "post", 1, None)]


def test_the_pairs_of_a_restore_point_are_put_back_newest_first():
    rows = pair(1, 40) + pair(3, 41) + pair(5, 41, at=1100.0) + pair(7, 41, post=False)
    run = Helper({(5, 6): made("u/a"), (3, 4): made("u/a", "u/b")})
    out = homeundo.HomeUndo(snaps=Home(rows), runner=run, brain=nobody).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert [(w, e) for w, e, _ in run.calls] == [(5, 6), (3, 4)]     # the pre is wanted, the post expected
    assert out.found and out.files == ["u/a", "u/b"]
    # "redo" goes from what the oldest put there back to what the newest turn left.
    assert sorted(out.redo_record(), key=lambda g: g["want"]) == [
        {"want": 4, "expect": 3, "paths": ["u/b"]}, {"want": 6, "expect": 3, "paths": ["u/a"]}]


def test_a_turn_that_undid_something_counts_from_that_moment_on():
    rows = pair(1, 41)
    rows[1].number = 6
    rows.insert(1, snapshots.Snapshot(3, "undone inside this turn", at=1010.0, data={"bombadil_mid": "41"}))
    rows.insert(2, snapshots.Snapshot(4, "undone inside this turn", at=1020.0, data={"bombadil_mid": "41"}))
    run = Helper()
    homeundo.HomeUndo(snaps=Home(rows), runner=run, brain=nobody).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert [(w, e) for w, e, _ in run.calls] == [(4, 6)]
    s = Home([])
    assert homeundo.HomeUndo(snaps=s).mark(41)
    asked_at(s.made[0])
    assert s.made == [("undone inside this turn", "single", None, {"bombadil_mid": 41})]


@pytest.mark.parametrize("answer, changed", [("[]", False), ('[{"path": "u/a"}]', True), ("nonsense", True)])
def test_whether_a_turn_changed_files(answer, changed):
    def run(cmd, **kw):
        assert cmd[3] == "changes"
        return subprocess.CompletedProcess(cmd, 0, answer, "")

    u = homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run)
    assert u.changed(snapshots.Snapshot(41, "turn:2: x", at=990.0)) is changed


def test_a_pair_from_before_a_reinstall_is_not_taken_for_this_restore_point():
    run = Helper()
    u = homeundo.HomeUndo(snaps=Home(pair(1, 41, at=1000.0)), runner=run, brain=nobody)
    assert not u.put_back(snapshots.Snapshot(41, "turn:2: x", at=90_000.0)).found
    assert run.calls == []


@pytest.mark.parametrize("rows, changed", [
    (["u/Notes/day.md"], False),                        # a note taken while a refused turn was up
    (["u/Notes", "u/Notes/day.md"], False),             # and the folder that the first note made
    (["u/mine.txt"], False),                            # a save the Brain saw
    (["u/Notes/day.md", "u/made.txt"], True),
    (["u/Nope"], True),
])
def test_what_you_saved_meanwhile_does_not_make_a_turn_one_that_changed_files(tmp_path, rows, changed):
    record = tmp_path / "state" / "bombadil" / "own-writes.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps([[1010.0, "/home/u/Notes/day.md"]]))

    def run(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 0, json.dumps([{"path": p} for p in rows]), "")

    def brain(op, **args):
        return {"paths": ["/home/u/mine.txt"], "covered": True}

    u = homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run, brain=brain)
    assert u.changed(snapshots.Snapshot(41, "turn:2: x", at=990.0)) is changed


def test_what_you_and_your_apps_wrote_during_the_turn_is_left():
    asked = []

    def brain(op, **args):
        asked.append((op, args["since"], args["until"]))
        return {"paths": ["/home/u/mine.txt", "/home/u/dir/", "/etc/hosts"], "covered": True}

    run = Helper()
    homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run, brain=brain).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert asked == [("written", 1000.0, 1035.0)]     # a few seconds past the second restore point
    assert run.calls[0][2] == {"leave": ["u/mine.txt", "u/dir/"], "since": 1000.0}


@pytest.mark.parametrize("watching", [True, False])
def test_a_note_written_during_the_turn_is_left_with_or_without_the_brain(tmp_path, watching):
    # agentd writes a "note:" line itself, while a turn runs or not, so it falls between the turn's restore points.
    record = tmp_path / "state" / "bombadil" / "own-writes.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps([[999.0, "/home/u/Notes/before.md"], [1010.0, "/home/u/Notes/today.md"],
                                  [1012.0, "/srv/elsewhere.md"], [1020.0, "/home/u/mine.txt"],
                                  [1036.0, "/home/u/Notes/after.md"]]))

    def brain(op, **args):
        if not watching:
            raise brain_client.BrainUnavailable("no")
        return {"paths": ["/home/u/mine.txt"], "covered": True}

    run = Helper()
    out = homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run, brain=brain).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert run.calls[0][2]["leave"] == ["u/Notes/today.md", "u/mine.txt"]
    assert out.unsure is False     # nothing was put back that could be a save the Brain missed


def test_what_bombadil_wrote_is_remembered_up_to_a_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(homeundo, "OWN_KEEP", 3)
    for n in range(5):
        homeundo.own_write(tmp_path / f"{n}.md")
    assert [Path(p).name for _, p in homeundo.own_writes()] == ["2.md", "3.md", "4.md"]


def test_a_record_that_cannot_be_read_names_nothing(tmp_path):
    record = tmp_path / "state" / "bombadil" / "own-writes.json"
    record.parent.mkdir(parents=True)
    record.write_text("not json")
    assert homeundo.own_writes() == []
    homeundo.own_write(tmp_path / "a.md")
    assert [Path(p).name for _, p in homeundo.own_writes()] == ["a.md"]


def test_what_putting_back_wrote_is_not_taken_for_your_save(home, monkeypatch):
    """An undo right after a turn (or a redo, then undo again) writes within the few seconds past its second restore
    point: the Brain is not asked about that time."""
    windows = []

    def brain(op, **args):
        windows.append((args["since"], args["until"]))
        return {"paths": [], "covered": True}

    rows = pair(1, 41)                                  # before at 1000, after at 1030
    rows[0].data["bombadil_at"] = "1000.4"
    root = snapshots.Snapshot(41, "turn:2: x", at=990.0)
    u = homeundo.HomeUndo(snaps=Home(rows), runner=Helper(), brain=brain)
    monkeypatch.setattr(time, "time", lambda: 1031.5)
    u.put_back(root)
    u.put_back(root)
    assert windows == [(1000.4, 1035.0), (1000.4, pytest.approx(1031.499))]
    # One that ran inside the turn (the agent's own undo) is before the second restore point: it cuts nothing.
    (paths.state_dir() / "undo-runs.json").write_text("[1012.0]")
    u.put_back(root)
    assert windows[-1] == (1000.4, 1035.0)


def test_without_the_brain_the_files_still_go_back():
    def brain(op, **args):
        raise brain_client.BrainUnavailable("no")

    run = Helper({(1, 2): made("u/a")})
    out = homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run, brain=brain).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert out.files == ["u/a"] and run.calls[0][2] == {"leave": [], "since": 1000.0} and out.unsure


def test_an_undo_the_brain_could_not_vouch_for_says_so(home):
    class Unsure(Files):
        def put_back(self, snap, starting=None):
            out = super().put_back(snap, starting)
            out.unsure = True
            return out

    _, text = undo(launcher.Launcher(snaps=Root(1), files=Unsure({1: ["a.txt"]})))
    assert text.endswith(" The Brain did not see everything written during that turn, so something you saved then "
                         "may have gone back too; redo brings it back.")


def test_a_helper_that_fails_is_one_line_not_an_exception():
    run = Helper(fail=subprocess.CalledProcessError(1, "sudo", stderr="bombadil-home-files: no snapshot 3\n"))
    out = homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run, brain=nobody).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert out.error == "bombadil-home-files: no snapshot 3"


def test_redo_asks_for_what_undo_moved():
    run = Helper({(2, 1): made("u/a")})
    out = homeundo.HomeUndo(snaps=Home([]), runner=run).redo([{"want": 2, "expect": 1, "paths": ["u/a"]}])
    assert run.calls == [(2, 1, {"paths": ["u/a"], "redo": True})] and out.files == ["u/a"]


def test_systemd_hears_of_units_that_went_back(home):
    ran = []
    report = {"written": ["u/.config/systemd/user/sync.service"], "files": [], "left": {}, "failed": {},
              "removed": ["u/.config/systemd/user/sync.timer", "u/.config/systemd/user/timers.target.wants/sync.timer",
                          "u/notes.md"]}

    def run(cmd, **kw):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps(report), "")

    homeundo.HomeUndo(snaps=Home(pair(1, 41)), runner=run, brain=nobody).put_back(
        snapshots.Snapshot(41, "turn:2: x", at=990.0))
    assert ran[1:] == [["systemctl", "--user", "stop", "sync.timer"], ["systemctl", "--user", "daemon-reload"]]


def test_home_undo_is_off_where_home_has_no_restore_points(tmp_path):
    u = homeundo.HomeUndo(snaps=snapshots.Snapshots("home", configs_dir=tmp_path))
    assert not u.available
    assert not u.put_back(snapshots.Snapshot(1, "turn:1: x")).found


def test_a_file_held_in_a_turn_since_the_undo_is_tried_once_more_then_given_up(home):
    s = Root(2)
    f = Files({1: ["one.txt"], 2: ["two.txt"]}, left={3: {"books.db": "a program has it open"}})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    lx.clear_undo()
    s.n = 3
    held = " Left books.db alone: a program has it open."
    assert undo(lx) == (True, "Nothing of “prompt 3” was put back; close the program and say undo again." + held)
    assert undo(lx) == (True, "Nothing of “prompt 3” was put back; say undo again to go further back." + held)
    assert "Already undone" in undo(lx)[1]
    undo(lx)
    assert s.rolled == [2, 1]


def test_a_line_that_changed_nothing_offers_no_redo_button(home):
    lx = launcher.Launcher(snaps=Root(1), files=Files({1: ["a.txt"]}))
    undo(lx)
    assert lx.offer_redo
    assert undo(lx) == (False, "Nothing to undo yet.")
    assert not lx.offer_redo and lx.can_redo()      # the undo before it is still there to redo


def test_a_turn_put_back_already_does_not_cost_an_undo_later(home, monkeypatch):
    s, f = Root(2), Files({1: ["one.txt"], 2: ["two.txt"], 3: ["three.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    lx.clear_undo()
    s.n = 3
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    assert undo(lx)[1].startswith("three.txt is as it was")
    undo(lx)
    assert s.rolled == [2, 1]
    assert undo(lx) == (False, "Nothing to undo yet.")


def test_undo_asked_in_a_turn_says_when_the_rest_of_it_cannot_be_undone(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", "3")

    class Unmarked(Files):
        def mark(self, root):
            return False

    _, text = undo(launcher.Launcher(snaps=Root(3), files=Unmarked({2: ["a.txt"]})))
    assert text.endswith(" What this turn changes from here on cannot be undone: no restore point could be taken.")


def test_a_redo_that_leaves_everything_does_not_say_redone(home, monkeypatch):
    class Changed(Files):
        def redo(self, record, cut=()):
            return homeundo.Outcome(found=True, left={"u/a.txt": "changed since"})

    lx = launcher.Launcher(snaps=Root(1), files=Changed({1: ["a.txt"]}))
    undo(lx)
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    assert redo(lx) == (False, ("Nothing was redone. The system stays as the undo left it. "
                                "Left a.txt alone: changed since."))


def test_redo_brings_back_the_turns_an_undo_found_covered_already(home):
    s, f = Root(2), Files({2: ["two.txt"]})
    lx = launcher.Launcher(snaps=s, files=f)
    undo(lx)
    lx.clear_undo()
    s.n = 3
    assert "Already undone" in undo(lx)[1]
    assert redo(lx)[0]
    assert lx.redone_turns() == [(2, 2000.0), (3, 3000.0)]
