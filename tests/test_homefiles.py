"""Putting the user's files back: only what is still as the turn left it, and nothing else is ever touched.

The restore points here are plain copies of the folder; tests/test_homefiles_btrfs.py does the same on a real
btrfs home with snapper, where that is possible."""

import contextlib
import errno
import io
import json
import os
import resource
import shutil
from pathlib import Path
from urllib.parse import quote

import pytest

from bombadil import homefiles


class Home:
    """A /home with one user, and numbered copies of it standing for restore points."""

    def __init__(self, tmp: Path):
        self.home = tmp / "home"
        self.snapshots = tmp / "snapshots"
        self.user = self.home / "u"
        self.user.mkdir(parents=True)
        self.number = 0

    def write(self, rel: str, text: str = "x") -> Path:
        path = self.user / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def read(self, rel: str) -> str:
        return (self.user / rel).read_text()

    def has(self, rel: str) -> bool:
        return os.path.lexists(self.user / rel)

    def snap(self) -> int:
        self.number += 1
        shutil.copytree(self.home, self.snapshots / str(self.number) / "snapshot", symlinks=True)
        return self.number

    def changes(self, pre, post) -> dict:
        return {c["path"]: c["state"] for c in homefiles.changes(pre, post, self.home, self.snapshots)}

    def put(self, want, expect, paths=None, leave=(), since=None, redo=False) -> dict:
        return homefiles.put(want, expect, paths, leave, self.home, self.snapshots, since=since, redo=redo)

    def redo(self, report, pre, post) -> dict:
        """As "redo" asks for it: what the undo moved, from the second restore point."""
        return self.put(post, pre, paths=report["written"] + report["removed"], redo=True)

    def turn(self, work) -> tuple[int, int]:
        """A turn: a restore point, what it does, another."""
        pre = self.snap()
        work()
        return pre, self.snap()


@pytest.fixture
def h(tmp_path):
    return Home(tmp_path)


def test_what_a_turn_changed_made_and_removed_goes_back(h):
    h.write("Documents/plan.txt", "before")
    h.write("Documents/old.txt", "keep me")

    def work():
        h.write("Documents/plan.txt", "after")
        h.write("Documents/new.txt", "made by the turn")
        (h.user / "Documents/old.txt").unlink()

    pre, post = h.turn(work)
    assert h.changes(pre, post) == {"u/Documents/plan.txt": "restorable", "u/Documents/new.txt": "restorable",
                                    "u/Documents/old.txt": "restorable"}
    report = h.put(pre, post)
    assert h.read("Documents/plan.txt") == "before" and h.read("Documents/old.txt") == "keep me"
    assert not h.has("Documents/new.txt")
    assert sorted(report["files"]) == ["u/Documents/new.txt", "u/Documents/old.txt", "u/Documents/plan.txt"]
    assert report["left"] == {} and report["failed"] == {}


def test_what_changed_since_the_turn_stays(h):
    h.write("notes.txt", "before")
    h.write("draft.txt", "before")

    def work():
        h.write("notes.txt", "by the turn")
        h.write("draft.txt", "by the turn")
        h.write("made.txt", "by the turn")

    pre, post = h.turn(work)
    h.write("notes.txt", "by me, after")        # edited since
    h.write("made.txt", "I kept working on it")
    assert h.changes(pre, post) == {"u/notes.txt": "changed", "u/made.txt": "changed", "u/draft.txt": "restorable"}
    report = h.put(pre, post)
    assert h.read("notes.txt") == "by me, after" and h.read("made.txt") == "I kept working on it"
    assert h.read("draft.txt") == "before"
    assert report["left"] == {"u/notes.txt": "changed since", "u/made.txt": "changed since"}
    assert report["files"] == ["u/draft.txt"]


def test_what_is_already_as_it_was_needs_nothing(h):
    h.write("a.txt", "before")
    pre, post = h.turn(lambda: h.write("a.txt", "after"))
    h.write("a.txt", "before")
    assert h.changes(pre, post) == {"u/a.txt": "back"}
    report = h.put(pre, post)
    assert report["files"] == [] and report["left"] == {}


def test_a_name_someone_else_wrote_is_left(h):
    h.write("a.txt", "before")
    h.write("b.txt", "before")
    pre, post = h.turn(lambda: (h.write("a.txt", "after"), h.write("b.txt", "after")))
    report = h.put(pre, post, leave={"u/a.txt"})
    assert h.read("a.txt") == "after" and h.read("b.txt") == "before"
    assert report["left"] == {"u/a.txt": "someone else wrote it during the turn"}


def test_a_file_you_wrote_that_the_turn_renamed_stays_where_it_is(numbered):
    # A note goes into the day's file while a turn that renames that file is running: the notes are not put in the
    # Trash as something the turn made.
    h = numbered
    old(h.write("Notes/day.md", "- 09:00 before\n"))

    def work():
        h.write("Notes/day.md", "- 09:00 before\n- 09:05 during\n")
        (h.user / "Notes/day.md").rename(h.user / "Notes/standup.md")

    pre, post = h.turn(work)
    report = h.put(pre, post, leave={"u/Notes/day.md"})
    assert h.read("Notes/standup.md") == "- 09:00 before\n- 09:05 during\n" and not h.has("Notes/day.md")
    assert report["left"] == {"u/Notes/standup.md": "someone else wrote it during the turn"}
    assert report["removed"] == [] and report["written"] == []


def test_a_note_taken_after_the_turn_renamed_the_days_file_keeps_both(numbered):
    h = numbered
    old(h.write("Notes/day.md", "- 09:00 before\n"))

    def work():
        (h.user / "Notes/day.md").rename(h.user / "Notes/standup.md")
        h.write("Notes/day.md", "- 09:05 during\n")

    pre, post = h.turn(work)
    report = h.put(pre, post, leave={"u/Notes/day.md"})
    assert h.read("Notes/day.md") == "- 09:05 during\n" and h.read("Notes/standup.md") == "- 09:00 before\n"
    assert set(report["left"]) == {"u/Notes/day.md", "u/Notes/standup.md"} and report["removed"] == []


def test_a_file_you_wrote_that_is_gone_is_said_to_be_gone(h):
    h.write("a.txt", "before")
    pre, post = h.turn(lambda: (h.user / "a.txt").unlink())
    report = h.put(pre, post, leave={"u/a.txt"})
    assert not h.has("a.txt")
    assert report["left"] == {"u/a.txt": "someone else wrote it during the turn, and it is gone"}


def test_a_folder_the_user_put_things_in_stays(h):
    pre, post = h.turn(lambda: h.write("project/readme.txt", "made"))
    h.write("project/mine.txt", "added by me")
    report = h.put(pre, post)
    assert not h.has("project/readme.txt") and h.read("project/mine.txt") == "added by me"
    assert report["left"] == {"u/project": "it holds other files now"}
    assert report["files"] == ["u/project/readme.txt"]


def test_new_and_removed_folders_go_back_whole(h):
    h.write("gone/deep/file.txt", "kept")
    (h.user / "empty").mkdir()

    def work():
        shutil.rmtree(h.user / "gone")
        h.write("made/inner/x.txt", "x")
        (h.user / "empty").rmdir()

    pre, post = h.turn(work)
    report = h.put(pre, post)
    assert h.read("gone/deep/file.txt") == "kept" and not h.has("made") and (h.user / "empty").is_dir()
    assert report["left"] == {} and report["failed"] == {}
    # Told of as files; a folder only where there is no file to tell of, or where it went to the Trash whole.
    assert sorted(report["files"]) == ["u/empty", "u/gone/deep/file.txt", "u/made"]


def test_a_file_that_became_a_folder_and_a_folder_that_became_a_file(h):
    h.write("one", "a file")
    h.write("two/inside", "a folder")

    def work():
        (h.user / "one").unlink()
        h.write("one/new", "n")
        shutil.rmtree(h.user / "two")
        h.write("two", "now a file")

    pre, post = h.turn(work)
    h.put(pre, post)
    assert h.read("one") == "a file" and h.read("two/inside") == "a folder"


def test_permissions_links_and_contents_are_compared(h):
    script = h.write("run.sh", "echo hi")
    script.chmod(0o700)
    (h.user / "link").symlink_to("run.sh")
    h.write("same.txt", "same")

    def work():
        script.chmod(0o755)
        (h.user / "link").unlink()
        (h.user / "link").symlink_to("same.txt")
        os.utime(h.user / "same.txt", (1, 1))          # only its time: no change

    pre, post = h.turn(work)
    assert set(h.changes(pre, post)) == {"u/run.sh", "u/link"}
    h.put(pre, post)
    assert (h.user / "run.sh").stat().st_mode & 0o777 == 0o700
    assert os.readlink(h.user / "link") == "run.sh"


def test_redo_puts_the_turn_back_and_leaves_later_changes(h):
    h.write("a.txt", "before")

    def work():
        h.write("a.txt", "after")
        h.write("new/b.txt", "after")

    pre, post = h.turn(work)
    undone = h.put(pre, post)
    paths = undone["written"] + undone["removed"]
    redone = h.put(post, pre, paths)
    assert h.read("a.txt") == "after" and h.read("new/b.txt") == "after"
    assert redone["left"] == {} and redone["failed"] == {}
    h.put(pre, post)
    h.write("a.txt", "edited after the undo")
    redone = h.put(post, pre, paths)
    assert h.read("a.txt") == "edited after the undo" and redone["left"] == {"u/a.txt": "changed since"}


def test_what_undo_never_touches(h):
    skipped = [".cache/thumbnails/x", ".local/state/bombadil/turns.jsonl", ".local/share/bombadil/mail/x",
               ".claude/projects/y", ".codex/z", ".config/chromium/Default/Preferences", ".gnupg/k", "Projects/repo/a",
               ".bash_history", "Apps/todo/data/list.json", ".config/systemd/user/bombadil-promise-x.timer",
               ".config/systemd/user/timers.target.wants/bombadil-promise-x.timer", "src/__pycache__/m.pyc",
               ".config/app/Cache/blob", ".config/app/state.sqlite", ".local/share/app/cookies.db",
               ".bombadil/memory.md"]
    kept = [".config/hypr/hyprland.lua", ".ssh/config", "Documents/ledger.sqlite", "Documents/cache/notes.txt",
            "Documents/run.log", "Apps/todo/main.qml", ".config/systemd/user/mine.timer", ".bombadil/routines.md"]
    pre, post = h.turn(lambda: [h.write(p, "made") for p in skipped + kept])
    assert {p.removeprefix("u/") for p in h.changes(pre, post)} >= set(kept)
    assert not {p.removeprefix("u/") for p in h.changes(pre, post)} & set(skipped)
    h.put(pre, post, paths=[f"u/{p}" for p in skipped + kept])
    assert all(h.has(p) for p in skipped)
    assert not any(h.has(p) for p in kept)


@pytest.mark.parametrize("first", ["", ".config"])
def test_a_folder_bombadil_puts_things_in_stays_when_the_turn_made_it(h, first):
    # The first promise or watcher makes ~/.config/systemd/user and the first thing learned ~/.bombadil. What
    # agentd put there while the turn ran is not the turn's, and a folder taken whole would take it along.
    if first:
        h.write(f"{first}/other.conf", "here before")
    units = [".config/systemd/user/bombadil-watch-meetings.timer",
             ".config/systemd/user/timers.target.wants/bombadil-watch-meetings.timer"]
    mine = [".config/systemd/user/mine.timer", ".config/new-tool/settings.ini", ".bombadil/routines.md"]
    pre, post = h.turn(lambda: [h.write(p, "made") for p in units + mine + [".bombadil/memory.md"]])
    report = h.put(pre, post)
    assert all(h.has(p) for p in units + [".bombadil/memory.md"])
    assert not any(h.has(p) for p in mine) and not h.has(".config/new-tool")
    assert report["left"] == {} and report["failed"] == {}
    redone = h.redo(report, pre, post)
    assert all(h.has(p) for p in units + mine + [".bombadil/memory.md"])
    assert redone["left"] == {} and redone["failed"] == {}


def test_paths_that_leave_the_home_are_refused(h, tmp_path):
    outside = tmp_path / "outside"
    outside.write_text("untouched")
    h.write("a.txt", "before")
    pre, post = h.turn(lambda: h.write("a.txt", "after"))
    report = h.put(pre, post, paths=["../outside", "/etc/hostname", "u/../../outside", "u//a.txt", "", "."])
    assert report["files"] == [] and report["left"] == {} and outside.read_text() == "untouched"


def test_a_symlink_put_where_a_folder_was_is_not_followed(h, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "a.txt").write_text("after")
    h.write("dir/a.txt", "before")
    pre, post = h.turn(lambda: h.write("dir/a.txt", "after"))
    shutil.rmtree(h.user / "dir")
    (h.user / "dir").symlink_to(elsewhere)
    report = h.put(pre, post)
    assert (elsewhere / "a.txt").read_text() == "after"      # not written through the link
    assert report["left"] == {"u/dir/a.txt": "changed since"}


def test_a_database_goes_back_with_its_write_ahead_log_or_not_at_all(h):
    h.write("Documents/books.db", "v1")

    def work():
        h.write("Documents/books.db", "v2")
        h.write("Documents/books.db-wal", "log")

    pre, post = h.turn(work)
    h.write("Documents/books.db-wal", "more log, since")
    report = h.put(pre, post)
    assert h.read("Documents/books.db") == "v2" and h.has("Documents/books.db-wal")
    assert set(report["left"]) == {"u/Documents/books.db", "u/Documents/books.db-wal"}


def test_a_database_left_alone_leaves_its_log_too(h):
    h.write("data.db", "v1")
    h.write("data.db-wal", "log v1")

    pre, post = h.turn(lambda: h.write("data.db-wal", "log v2"))
    h.write("data.db", "checkpointed since")
    report = h.put(pre, post)
    assert h.read("data.db-wal") == "log v2" and set(report["left"]) == {"u/data.db-wal"}


def test_the_command_line(h, capsys, monkeypatch):
    h.write("a.txt", "before")
    pre, post = h.turn(lambda: h.write("a.txt", "after"))
    args = ["--home", str(h.home), "--snapshots", str(h.snapshots)]
    assert homefiles.main([*args, "changes", str(pre), str(post)]) == 0
    assert json.loads(capsys.readouterr().out) == [{"path": "u/a.txt", "state": "restorable", "dir": False}]
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"leave": []})))
    assert homefiles.main([*args, "put", str(pre), str(post)]) == 0
    assert json.loads(capsys.readouterr().out)["files"] == ["u/a.txt"] and h.read("a.txt") == "before"
    assert homefiles.main([*args, "changes", "41", "42"]) == 1
    assert "bombadil-home-files:" in capsys.readouterr().err


def trash(h: Home) -> Path:
    return h.user / ".local/share/Trash"


def test_what_undo_takes_away_goes_to_the_trash_where_it_can_be_put_back(h):
    h.write("Documents/old.txt", "x")
    pre, post = h.turn(lambda: h.write("Documents/a report.txt", "the only copy"))
    report = h.put(pre, post)
    assert not h.has("Documents/a report.txt") and report["removed"] == ["u/Documents/a report.txt"]
    assert (trash(h) / "files/a report.txt").read_text() == "the only copy"
    info = (trash(h) / "info/a report.txt.trashinfo").read_text()
    assert info.startswith("[Trash Info]\n") and "DeletionDate=" in info
    assert f"Path={quote(str(h.user / 'Documents/a report.txt'))}\n" in info


def test_the_trash_never_gets_a_name_twice(h):
    pre, post = h.turn(lambda: h.write("a.txt", "new"))
    h.write(".local/share/Trash/files/a.txt", "trashed long ago")
    h.put(pre, post)
    assert (trash(h) / "files/a.txt").read_text() == "trashed long ago"
    assert (trash(h) / "files/a 2.txt").read_text() == "new"
    assert (trash(h) / "info/a 2.txt.trashinfo").exists()


def test_a_folder_the_turn_made_goes_to_the_trash_in_one_piece_and_redo_brings_it_back(h):
    pre, post = h.turn(lambda: [h.write("site/index.html", "i"), h.write("site/css/main.css", "c"),
                                h.write("site/node_modules/dep/index.js", "d")])
    report = h.put(pre, post)
    assert not h.has("site") and (trash(h) / "files/site/css/main.css").read_text() == "c"
    assert (trash(h) / "files/site/node_modules/dep/index.js").exists()      # the whole of it
    assert report["files"] == ["u/site"] and report["left"] == {} and report["failed"] == {}
    redone = h.put(post, pre, report["written"] + report["removed"])
    assert h.read("site/index.html") == "i" and h.read("site/css/main.css") == "c"
    assert redone["left"] == {} and redone["failed"] == {}


def test_a_folder_that_holds_something_newer_is_not_taken_whole(h):
    pre, post = h.turn(lambda: [h.write("made/a.txt", "a"), h.write("made/b.txt", "b")])
    h.write("made/a.txt", "edited since")
    report = h.put(pre, post)
    assert h.read("made/a.txt") == "edited since" and not h.has("made/b.txt")
    assert (trash(h) / "files/b.txt").read_text() == "b"
    assert report["left"] == {"u/made/a.txt": "changed since", "u/made": "it holds other files now"}


def test_what_the_turn_trashed_comes_back_and_the_trash_keeps_it_too(h):
    h.write("Documents/a.txt", "mine")

    def work():
        h.write(".local/share/Trash/files/a.txt", "mine")
        h.write(".local/share/Trash/info/a.txt.trashinfo", "[Trash Info]\n")
        (h.user / "Documents/a.txt").unlink()

    pre, post = h.turn(work)
    report = h.put(pre, post)
    assert h.read("Documents/a.txt") == "mine" and h.has(".local/share/Trash/files/a.txt")
    assert report["left"] == {} and report["files"] == ["u/Documents/a.txt"]


def test_a_trash_the_turn_emptied_comes_back(h):
    h.write(".local/share/Trash/files/keep.txt", "still wanted")
    pre, post = h.turn(lambda: (h.user / ".local/share/Trash/files/keep.txt").unlink())
    h.put(pre, post)
    assert h.read(".local/share/Trash/files/keep.txt") == "still wanted"


def test_git_objects_stay_but_the_rest_of_the_repository_goes_back(h):
    h.write("repo/.git/HEAD", "ref: refs/heads/main\n")
    h.write("repo/.git/refs/heads/main", "1111\n")
    h.write("repo/.git/objects/11/aa", "old commit")

    def work():
        h.write("repo/.git/refs/heads/main", "2222\n")
        h.write("repo/.git/objects/22/bb", "new commit")
        h.write("repo/f.txt", "new file")

    pre, post = h.turn(work)
    report = h.put(pre, post)
    assert h.read("repo/.git/refs/heads/main") == "1111\n" and not h.has("repo/f.txt")
    assert h.read("repo/.git/objects/22/bb") == "new commit"      # a branch made since may need it
    assert report["left"] == {} and report["failed"] == {}
    assert not any("objects" in p for p in report["removed"] + report["files"])


def test_a_repository_the_turn_made_goes_to_the_trash_whole(h):
    pre, post = h.turn(lambda: [h.write("new/.git/objects/11/aa", "c"), h.write("new/.git/HEAD", "h")])
    report = h.put(pre, post)
    assert not h.has("new") and (trash(h) / "files/new/.git/objects/11/aa").exists()
    assert report["files"] == ["u/new"]


def test_a_file_a_program_has_open_for_writing_is_left(h):
    h.write("notes.txt", "before")
    pre, post = h.turn(lambda: h.write("notes.txt", "after"))
    with open(h.user / "notes.txt", "a"):
        report = h.put(pre, post)
    assert h.read("notes.txt") == "after" and report["left"] == {"u/notes.txt": "a program has it open"}
    assert h.put(pre, post)["files"] == ["u/notes.txt"] and h.read("notes.txt") == "before"


def test_a_database_a_program_has_open_is_left_with_its_log(h):
    db = h.write("Documents/books.db", "v1")

    def work():
        db.write_text("v2")
        h.write("Documents/books.db-wal", "log")

    pre, post = h.turn(work)
    with open(db, "r+"):
        report = h.put(pre, post)
    assert h.read("Documents/books.db") == "v2" and h.has("Documents/books.db-wal")
    assert set(report["left"]) == {"u/Documents/books.db", "u/Documents/books.db-wal"}


def test_a_database_someone_else_wrote_is_left_with_its_log(h):
    h.write("Documents/books.db", "v1")
    pre, post = h.turn(lambda: [h.write("Documents/books.db", "v2"), h.write("Documents/books.db-wal", "log")])
    report = h.put(pre, post, leave={"u/Documents/books.db"})
    assert h.read("Documents/books.db") == "v2" and h.has("Documents/books.db-wal")
    assert set(report["left"].values()) == {"someone else wrote it during the turn"}


def test_a_hidden_database_and_its_journal_are_treated_as_one(h):
    pre, post = h.turn(lambda: [h.write(".config/app/state.vscdb", "s"), h.write(".config/app/state.vscdb-journal", "j"),
                                h.write(".config/app/data", "d"), h.write(".config/app/data-journal", "j"),
                                h.write("Documents/x.db-shm", "shm")])
    paths = {p.removeprefix("u/") for p in h.changes(pre, post)}
    assert paths & {".config/app/state.vscdb", ".config/app/state.vscdb-journal", "Documents/x.db-shm"} == set()
    assert {".config/app/data", ".config/app/data-journal"} <= paths


@contextlib.contextmanager
def only_free_descriptors(count: int):
    """A limit that leaves exactly `count` file descriptors to open. Counting /proc/self/fd is not enough: a thread
    that an earlier test left in accept() holds a number that is listed nowhere."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)

    def free() -> int:
        held = []
        try:
            while len(held) < count:
                held.append(os.dup(0))
        except OSError:
            pass
        finally:
            for fd in held:
                os.close(fd)
        return len(held)

    try:
        limit = len(os.listdir("/proc/self/fd"))
        resource.setrlimit(resource.RLIMIT_NOFILE, (limit, hard))
        while free() < count:
            limit += 1
            resource.setrlimit(resource.RLIMIT_NOFILE, (limit, hard))
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def test_many_files_do_not_run_out_of_open_files(h):
    for i in range(150):
        h.write(f"many/{i}.txt", "before")
    h.write("many/books.db", "before")

    def work():
        for i in range(150):
            h.write(f"many/{i}.txt", "after")
        h.write("many/books.db", "after")
        h.write("many/books.db-wal", "log")

    pre, post = h.turn(work)
    with only_free_descriptors(40):
        report = h.put(pre, post)
    assert report["failed"] == {} and report["left"] == {}
    assert h.read("many/149.txt") == "before" and h.read("many/books.db") == "before"
    assert not h.has("many/books.db-wal") and len(report["files"]) == 152


def test_running_out_of_open_files_is_an_error_never_a_missing_folder(h, monkeypatch):
    h.write("dir/a.txt", "x")
    tree = homefiles.Tree(h.home)
    real = homefiles._open_dir

    def refuse(name, dir_fd=None):
        if name == "dir":
            raise OSError(errno.EMFILE, "Too many open files")
        return real(name, dir_fd)

    monkeypatch.setattr(homefiles, "_open_dir", refuse)
    with pytest.raises(OSError):
        tree.parent("u/dir/a.txt")
    tree.close()


def test_one_file_that_cannot_be_written_does_not_lose_the_report(h, monkeypatch):
    h.write("a.txt", "before")
    h.write("b.txt", "before")
    pre, post = h.turn(lambda: (h.write("a.txt", "after"), h.write("b.txt", "after")))
    real = homefiles._Put._write_file

    def fail_a(self, was, fd, name, expected):
        if name == "a.txt":
            raise OSError(errno.ENOSPC, "No space left on device")
        return real(self, was, fd, name, expected)

    monkeypatch.setattr(homefiles._Put, "_write_file", fail_a)
    report = h.put(pre, post)
    assert report["failed"] == {"u/a.txt": "No space left on device"} and report["files"] == ["u/b.txt"]


@pytest.fixture
def numbered(h, monkeypatch):
    """btrfs gives a file or folder the same number in every restore point and through a rename. Copies do not, so
    the numbers are remembered here."""
    kept: dict[int, int] = {}
    copy_snap = h.snap

    def snap() -> int:
        number = copy_snap()
        copy = h.snapshots / str(number) / "snapshot"
        for folder, dirs, files in os.walk(h.home):
            for name in dirs + files:
                original = os.path.join(folder, name)
                kept[os.lstat(copy / os.path.relpath(original, h.home)).st_ino] = os.lstat(original).st_ino
        return number

    h.snap = snap
    monkeypatch.setattr(homefiles, "_ino", lambda e: kept.get(e.st.st_ino, e.st.st_ino))
    return h


def old(path: Path) -> Path:
    """Written long before the turn."""
    os.utime(path, (1_000_000, 1_000_000))
    return path


def test_a_folder_the_turn_renamed_is_renamed_back_with_everything_in_it(numbered):
    h = numbered
    old(h.write("Apps/todo/main.qml", "v1"))
    old(h.write("Apps/todo/data/items.json", "[1]"))

    def work():
        (h.user / "Apps/todo").rename(h.user / "Apps/tasks")
        h.write("Apps/tasks/main.qml", "v2")
        h.write("Apps/tasks/new.qml", "added by the turn")

    pre, post = h.turn(work)
    h.write("Apps/tasks/data/items.json", "[1, 2]")       # the app is used afterwards
    report = h.put(pre, post, since=2_000_000)
    assert h.read("Apps/todo/main.qml") == "v1" and h.read("Apps/todo/data/items.json") == "[1, 2]"
    assert not h.has("Apps/todo/new.qml") and not h.has("Apps/tasks")
    assert report["left"] == {} and report["failed"] == {}
    assert sorted(report["files"]) == ["u/Apps/todo/main.qml", "u/Apps/todo/new.qml"]
    redone = h.redo(report, pre, post)
    assert h.read("Apps/tasks/main.qml") == "v2" and h.read("Apps/tasks/data/items.json") == "[1, 2]"
    assert h.read("Apps/tasks/new.qml") == "added by the turn" and not h.has("Apps/todo")
    assert redone["left"] == {} and redone["failed"] == {}


def test_a_folder_the_turn_moved_into_another_comes_back_with_its_hidden_database(numbered):
    h = numbered
    old(h.write("Documents/ledger/notes.txt", "n"))
    old(h.write("Documents/ledger/.data/books.db", "books"))

    def work():
        (h.user / "Archive").mkdir()
        (h.user / "Documents/ledger").rename(h.user / "Archive/ledger")

    pre, post = h.turn(work)
    report = h.put(pre, post, since=2_000_000)
    assert h.read("Documents/ledger/.data/books.db") == "books" and not h.has("Archive")
    assert "u/Documents/ledger" in report["files"] and report["left"] == {} and report["failed"] == {}
    h.redo(report, pre, post)
    assert h.read("Archive/ledger/.data/books.db") == "books" and not h.has("Documents/ledger")


def test_a_folder_the_turn_trashed_is_moved_back_out_of_the_trash(numbered):
    h = numbered
    old(h.write("site/index.html", "i"))
    old(h.write("site/data.sqlite", "s"))
    old(h.write("site/.cache/x.db", "c"))

    def work():
        (h.user / ".local/share/Trash/files").mkdir(parents=True)
        (h.user / ".local/share/Trash/info").mkdir()
        (h.user / "site").rename(h.user / ".local/share/Trash/files/site")
        h.write(".local/share/Trash/info/site.trashinfo", "[Trash Info]\nPath=site\n")

    pre, post = h.turn(work)
    report = h.put(pre, post, since=2_000_000)
    assert h.read("site/.cache/x.db") == "c" and h.read("site/index.html") == "i"
    assert not (trash(h) / "files/site").exists() and not (trash(h) / "info/site.trashinfo").exists()
    assert report["failed"] == {}
    h.redo(report, pre, post)
    assert not h.has("site") and (trash(h) / "files/site/index.html").read_text() == "i"
    assert (trash(h) / "info/site.trashinfo").exists()


def test_a_folder_is_not_renamed_back_over_one_made_since(numbered):
    h = numbered
    old(h.write("Apps/todo/main.qml", "v1"))
    old(h.write("Apps/todo/data/items.json", "[1]"))
    pre, post = h.turn(lambda: (h.user / "Apps/todo").rename(h.user / "Apps/tasks"))
    h.write("Apps/todo/mine.txt", "made since")
    report = h.put(pre, post, since=2_000_000)
    assert h.read("Apps/tasks/data/items.json") == "[1]" and h.read("Apps/tasks/main.qml") == "v1"
    assert h.read("Apps/todo/mine.txt") == "made since" and h.read("Apps/todo/main.qml") == "v1"
    assert report["left"] == {"u/Apps/tasks": "it holds data undo does not move"}


@pytest.mark.parametrize("kept", ["Apps/tasks/data/items.json", "Apps/tasks/.data/books.db",
                                  "Apps/tasks/.store/state.sqlite"])
def test_a_folder_that_took_older_data_with_it_is_not_taken_to_the_trash(h, kept):
    inner = kept.removeprefix("Apps/tasks/")
    old(h.write(f"Apps/todo/{inner}", "mine"))
    h.write("Apps/todo/main.qml", "v1")
    pre, post = h.turn(lambda: (h.user / "Apps/todo").rename(h.user / "Apps/tasks"))
    report = h.put(pre, post, since=2_000_000)
    assert h.read(kept) == "mine" and h.read("Apps/tasks/main.qml") == "v1"
    assert h.read("Apps/todo/main.qml") == "v1"
    assert report["left"] == {"u/Apps/tasks": "it holds data undo does not move"} and report["failed"] == {}


def test_data_the_turn_made_goes_with_its_app_and_redo_brings_it_back(h):
    pre, post = h.turn(lambda: [h.write("Apps/new/main.qml", "v1"), h.write("Apps/new/data/seed.json", "[]"),
                                h.write("Apps/new/.cache/big.db", "x")])
    report = h.put(pre, post, since=0)      # everything in it is from the turn
    assert not h.has("Apps/new") and report["left"] == {}
    redone = h.redo(report, pre, post)
    assert h.read("Apps/new/data/seed.json") == "[]" and h.read("Apps/new/.cache/big.db") == "x"
    assert redone["left"] == {} and redone["failed"] == {}


def repository(h: Home, rel: str, head: str = "1111") -> None:
    h.write(f"{rel}/HEAD", "ref: refs/heads/main\n")
    h.write(f"{rel}/refs/heads/main", f"{head}\n")
    h.write(f"{rel}/objects/11/aa", "first commit")
    h.write(f"{rel}/index", head)


def commit(h: Home, rel: str, name: str) -> None:
    h.write(f"{rel}/objects/{name[:2]}/{name}", f"commit {name}")
    h.write(f"{rel}/refs/heads/main", f"{name}\n")
    h.write(f"{rel}/index", name)


@pytest.mark.parametrize("gitdir", ["srv/thing.git", "repo/.git/modules/vendor"])
def test_objects_stay_in_a_bare_repository_and_a_submodules(h, gitdir):
    if "modules" in gitdir:
        repository(h, "repo/.git")
    repository(h, gitdir)
    pre, post = h.turn(lambda: commit(h, gitdir, "2222"))
    commit(h, gitdir, "3333")       # the user commits on top
    report = h.put(pre, post)
    assert h.read(f"{gitdir}/objects/22/2222") == "commit 2222" and h.read(f"{gitdir}/refs/heads/main") == "3333\n"
    assert report["failed"] == {} and not any("objects" in p for p in report["removed"])


def test_large_file_storage_stays_in_a_repository(h):
    repository(h, "repo/.git")
    pre, post = h.turn(lambda: h.write("repo/.git/lfs/objects/ab/cd", "big"))
    h.put(pre, post)
    assert h.read("repo/.git/lfs/objects/ab/cd") == "big"


def test_a_repository_the_turn_made_is_kept_whole_once_committed_to(h):
    h.write("Documents/mine.txt", "mine")
    pre, post = h.turn(lambda: [repository(h, "Documents/.git"), h.write("Documents/turn.txt", "t")])
    commit(h, "Documents/.git", "2222")
    report = h.put(pre, post)
    assert h.read("Documents/.git/HEAD") == "ref: refs/heads/main\n"
    assert h.read("Documents/.git/objects/11/aa") == "first commit" and h.read("Documents/.git/index") == "2222"
    assert not h.has("Documents/turn.txt") and h.read("Documents/mine.txt") == "mine"
    assert report["left"]["u/Documents/.git"] == "it is a git repository with newer changes"


def test_a_repository_in_a_folder_the_turn_made_is_kept_when_someone_else_wrote_in_it(h):
    pre, post = h.turn(lambda: [repository(h, "project/.git"), h.write("project/a.py", "a")])
    report = h.put(pre, post, leave={"u/project/.git/refs/heads/main"})
    assert h.read("project/.git/refs/heads/main") == "1111\n" and h.read("project/.git/HEAD")
    assert not h.has("project/a.py")
    assert report["left"]["u/project/.git"] == "it is a git repository with newer changes"


def database(h: Home, journal: str) -> tuple[int, int]:
    h.write("Documents/books.db", "v1")
    if journal == "-journal":
        h.write("Documents/books.db-journal", "j1")
    return h.turn(lambda: [h.write("Documents/books.db", "v2"), h.write(f"Documents/books.db{journal}", "of v2")])


def as_the_turn_left_it(h: Home, journal: str) -> bool:
    return (h.read("Documents/books.db") == "v2" and h.read(f"Documents/books.db{journal}") == "of v2"
            and not list((h.user / "Documents").glob(homefiles.TMP_PREFIX + "*")))


def test_a_log_that_cannot_go_to_the_trash_keeps_the_database_with_it(h, tmp_path):
    pre, post = database(h, "-wal")
    (h.user / ".local/share").mkdir(parents=True)
    (h.user / ".local/share/Trash").symlink_to(tmp_path)
    report = h.put(pre, post)
    assert as_the_turn_left_it(h, "-wal")
    assert set(report["failed"]) == {"u/Documents/books.db", "u/Documents/books.db-wal"} and report["files"] == []


def test_a_database_that_cannot_be_copied_keeps_its_log_where_it_is(h, monkeypatch):
    pre, post = database(h, "-wal")

    def full(src, dst):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(homefiles, "_copy", full)
    report = h.put(pre, post)
    assert as_the_turn_left_it(h, "-wal") and set(report["failed"].values()) == {"No space left on device"}
    assert not (trash(h) / "files/books.db-wal").exists() and report["removed"] == []


def test_a_rename_that_fails_part_way_puts_the_database_back_together(h, monkeypatch):
    pre, post = database(h, "-journal")
    real = os.replace

    def replace(src, dst, **kw):
        if dst == "books.db-journal":
            raise OSError(errno.EIO, "Input/output error")
        return real(src, dst, **kw)

    monkeypatch.setattr(os, "replace", replace)
    report = h.put(pre, post)
    assert as_the_turn_left_it(h, "-journal")
    assert set(report["failed"].values()) == {"Input/output error"} and report["files"] == []


def test_tags_added_since_the_turn_stay_on_the_file_that_goes_back(h):
    path = h.write("photo.txt", "before")
    os.setxattr(path, "user.xdg.comment", b"old")
    pre, post = h.turn(lambda: path.write_text("after"))
    os.setxattr(path, "user.xdg.tags", b"holiday")
    os.setxattr(path, "user.xdg.comment", b"newer")
    h.put(pre, post)
    assert path.read_text() == "before"
    assert os.getxattr(path, "user.xdg.tags") == b"holiday" and os.getxattr(path, "user.xdg.comment") == b"newer"


def test_undo_does_not_take_the_name_of_a_trash_entry_it_brings_back(h):
    h.write(".local/share/Trash/files/report.pdf", "old, trashed by the user")
    h.write(".local/share/Trash/info/report.pdf.trashinfo", "[Trash Info]\n")

    def work():
        (h.user / ".local/share/Trash/files/report.pdf").unlink()
        (h.user / ".local/share/Trash/info/report.pdf.trashinfo").unlink()
        h.write("report.pdf", "made by the turn")

    pre, post = h.turn(work)
    report = h.put(pre, post)
    assert (trash(h) / "files/report.pdf").read_text() == "old, trashed by the user"
    assert (trash(h) / "files/report 2.pdf").read_text() == "made by the turn"
    assert report["left"] == {} and report["failed"] == {}


def test_stashes_and_branches_go_back_whatever_they_are_called(h):
    """Inside a repository "logs" and "cache" are names like any other, not places a program keeps what it can make
    again."""
    repository(h, "repo/.git")
    kept = ("repo/.git/refs/stash", "repo/.git/logs/refs/stash", "repo/.git/refs/heads/logs/ci",
            "repo/.git/logs/refs/heads/logs/ci", "repo/.git/refs/heads/cache")
    for rel in kept:
        h.write(rel, "1111\n")

    def work():
        for rel in kept:
            (h.user / rel).unlink()
        h.write("repo/.git/index.lock", "of a git still running")

    pre, post = h.turn(work)
    report = h.put(pre, post)
    assert all(h.read(rel) == "1111\n" for rel in kept)
    assert h.has("repo/.git/index.lock") and report["left"] == {} and report["failed"] == {}


@pytest.mark.parametrize("private", [".gnupg/private.key", ".local/share/keyrings/login.keyring",
                                     "Apps/todo/data/items.json"])
def test_what_undo_never_takes_back_is_not_lost_by_being_moved(numbered, private):
    h = numbered
    old(h.write(private, "the only copy"))
    (h.user / "Documents").mkdir()
    pre, post = h.turn(lambda: (h.user / private).rename(h.user / "Documents/moved"))
    report = h.put(pre, post, since=2_000_000)
    assert h.read("Documents/moved") == "the only copy" and report["removed"] == []
    assert report["left"] == {"u/Documents/moved": "it was moved from a place undo does not change"}


def test_folders_renamed_inside_a_renamed_folder_all_go_back(numbered):
    h = numbered
    old(h.write("work/inner/a.txt", "a"))

    def work():
        (h.user / "work/inner").rename(h.user / "work/renamed")
        (h.user / "work").rename(h.user / "archive")

    pre, post = h.turn(work)
    report = h.put(pre, post, since=2_000_000)
    assert h.read("work/inner/a.txt") == "a" and not h.has("work/renamed") and not h.has("archive")
    assert report["left"] == {} and report["failed"] == {} and not (trash(h) / "files").exists()
    h.redo(report, pre, post)
    assert h.read("archive/renamed/a.txt") == "a" and not h.has("work")


def test_a_second_try_knows_a_folder_that_was_already_renamed_back(numbered, monkeypatch):
    h = numbered
    old(h.write("Apps/todo/main.qml", "v1"))

    def work():
        (h.user / "Apps/todo").rename(h.user / "Apps/tasks")
        h.write("Apps/tasks/main.qml", "v2")

    pre, post = h.turn(work)
    real = homefiles._Put._write_file

    def full(self, was, fd, name, expected):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(homefiles._Put, "_write_file", full)
    first = h.put(pre, post, since=2_000_000)
    assert first["failed"] == {"u/Apps/todo/main.qml": "No space left on device"}
    assert h.read("Apps/todo/main.qml") == "v2"
    monkeypatch.setattr(homefiles._Put, "_write_file", real)
    again = h.put(pre, post, since=2_000_000)
    assert h.read("Apps/todo/main.qml") == "v1" and not h.has("Apps/tasks")
    assert again["left"] == {} and again["failed"] == {} and again["removed"] == []


def test_a_folder_that_replaced_a_file_stays_when_the_file_cannot_be_copied_back(h, monkeypatch):
    h.write("thing", "a file")

    def work():
        (h.user / "thing").unlink()
        h.write("thing/inside.txt", "now a folder")

    pre, post = h.turn(work)

    def full(src, dst):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(homefiles, "_copy", full)
    report = h.put(pre, post)
    assert h.read("thing/inside.txt") == "now a folder" and report["failed"] == {"u/thing": "No space left on device"}
    assert not list(h.user.glob(homefiles.TMP_PREFIX + "*"))


def test_a_run_that_stopped_after_making_room_is_finished_by_the_next(h):
    h.write("thing", "a file")

    def work():
        (h.user / "thing").unlink()
        h.write("thing/inside.txt", "now a folder")

    pre, post = h.turn(work)
    shutil.rmtree(h.user / "thing")     # as far as a run got before the machine went off
    report = h.put(pre, post)
    assert h.read("thing") == "a file" and report["left"] == {} and report["failed"] == {}


def test_a_database_the_turn_trashed_comes_back_and_the_trash_is_left_as_it_is(h):
    h.write("Documents/books.db", "books")
    h.write("Documents/books.db-wal", "log")

    def work():
        files = h.user / ".local/share/Trash/files"
        files.mkdir(parents=True)
        for name in ("books.db", "books.db-wal"):
            (h.user / "Documents" / name).rename(files / name)

    pre, post = h.turn(work)
    report = h.put(pre, post)
    assert h.read("Documents/books.db") == "books" and h.read("Documents/books.db-wal") == "log"
    assert sorted(os.listdir(trash(h) / "files")) == ["books.db", "books.db-wal"] and report["failed"] == {}


@pytest.mark.parametrize("used_since", [False, True])
def test_a_worktree_goes_with_its_place_in_the_repository_or_both_stay(h, used_since):
    repository(h, "repo/.git")

    def work():
        h.write("repo/.git/worktrees/wt/HEAD", "ref: refs/heads/wt\n")
        h.write("repo/.git/worktrees/wt/commondir", "../..\n")
        h.write("repo/.git/worktrees/wt/gitdir", f"{h.user}/wt/.git\n")
        h.write("wt/.git", f"gitdir: {h.user}/repo/.git/worktrees/wt\n")
        h.write("wt/f.txt", "checked out")

    pre, post = h.turn(work)
    if used_since:
        h.write("repo/.git/worktrees/wt/index", "something staged since")
    report = h.put(pre, post)
    assert h.has("wt/.git") is used_since and h.has("repo/.git/worktrees/wt/HEAD") is used_since
    assert h.has("repo/.git/HEAD") and report["failed"] == {}
    if used_since:
        assert report["left"]["u/wt/.git"] == "it is a git repository with newer changes"
