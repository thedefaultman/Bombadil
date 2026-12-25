"""Putting the user's files back: only what is still as the turn left it, and nothing else is ever touched.

The restore points here are plain copies of the folder; tests/test_homefiles_btrfs.py does the same on a real
btrfs home with snapper, where that is possible."""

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

    def put(self, want, expect, paths=None, leave=()) -> dict:
        return homefiles.put(want, expect, paths, leave, self.home, self.snapshots)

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
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (len(os.listdir("/proc/self/fd")) + 40, hard))
    try:
        report = h.put(pre, post)
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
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
