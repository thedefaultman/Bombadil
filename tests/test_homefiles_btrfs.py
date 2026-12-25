"""Putting files back on a real btrfs home: read-only snapshots, subvolumes inside it, reflinked copies.

Set BOMBADIL_BTRFS_DIR to a folder on btrfs that this user can make subvolumes in (run as root). For one:

    truncate -s 1G /tmp/bt.img && mkfs.btrfs -q /tmp/bt.img && mkdir /tmp/bt && mount -o loop /tmp/bt.img /tmp/bt
    BOMBADIL_BTRFS_DIR=/tmp/bt python -m pytest tests/test_homefiles_btrfs.py
"""

import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from bombadil import homefiles

WHERE = os.environ.get("BOMBADIL_BTRFS_DIR")
pytestmark = pytest.mark.skipif(not WHERE or not shutil.which("btrfs"), reason="no btrfs folder given")


def btrfs(*args):
    subprocess.run(["btrfs", "subvolume", *args], check=True, capture_output=True)


class Home:
    """A home subvolume with restore points in .snapshots, as snapper lays it out."""

    def __init__(self, root: Path):
        self.root = root
        self.home = root / "home"
        self.snapshots = self.home / ".snapshots"
        btrfs("create", str(self.home))
        btrfs("create", str(self.snapshots))
        self.user = self.home / "u"
        self.user.mkdir()
        btrfs("create", str(self.user / "Projects"))      # its own subvolume: in no restore point
        self.number = 0

    def snap(self) -> int:
        self.number += 1
        folder = self.snapshots / str(self.number)
        folder.mkdir()
        btrfs("snapshot", "-r", str(self.home), str(folder / "snapshot"))
        return self.number

    def close(self):
        for n in range(1, self.number + 1):
            btrfs("delete", str(self.snapshots / str(n) / "snapshot"))
        for sub in (self.user / "Projects", self.snapshots, self.home):
            btrfs("delete", str(sub))


@pytest.fixture
def h():
    root = Path(WHERE) / f"homefiles-{uuid.uuid4().hex[:8]}"
    root.mkdir()
    home = Home(root)
    try:
        yield home
    finally:
        home.close()
        root.rmdir()


def test_put_back_on_btrfs(h):
    u = h.user
    (u / "big.bin").write_bytes(os.urandom(4 << 20))
    original = (u / "big.bin").read_bytes()
    (u / "kept.txt").write_text("before")
    (u / "Projects" / "p.txt").write_text("project before")
    pre = h.snap()
    (u / "big.bin").write_bytes(b"short")
    (u / "kept.txt").write_text("after")
    (u / "made").mkdir()
    (u / "made" / "new.txt").write_text("new")
    (u / "Projects" / "p.txt").write_text("project after")
    post = h.snap()

    changed = {c["path"]: c["state"] for c in homefiles.changes(pre, post, h.home, h.snapshots)}
    assert changed == {"u/big.bin": "restorable", "u/kept.txt": "restorable", "u/made": "restorable",
                       "u/made/new.txt": "restorable"}      # Projects is the placeholder, and stays out
    report = homefiles.put(pre, post, home=h.home, snapshots=h.snapshots)
    assert report["left"] == {} and report["failed"] == {}
    assert (u / "big.bin").read_bytes() == original and (u / "kept.txt").read_text() == "before"
    assert not (u / "made").exists() and (u / "Projects" / "p.txt").read_text() == "project after"
    assert (u / "big.bin").stat().st_uid == os.getuid()

    # And back again from the "after" point, which still holds all of it.
    paths = report["written"] + report["removed"]
    redone = homefiles.put(post, pre, paths, home=h.home, snapshots=h.snapshots)
    assert redone["left"] == {} and redone["failed"] == {}
    assert (u / "kept.txt").read_text() == "after" and (u / "made" / "new.txt").read_text() == "new"


def test_a_subvolume_made_in_the_turn_is_never_removed(h):
    u = h.user
    pre = h.snap()
    btrfs("create", str(u / "volume"))
    (u / "volume" / "inside.txt").write_text("not in any restore point")
    post = h.snap()
    try:
        report = homefiles.put(pre, post, home=h.home, snapshots=h.snapshots)
        assert (u / "volume" / "inside.txt").read_text() == "not in any restore point"
        assert report["files"] == []
    finally:
        btrfs("delete", str(u / "volume"))


def test_a_volume_that_replaced_a_folder_is_not_written_into(h):
    u = h.user
    (u / "data").mkdir()
    (u / "data" / "a.txt").write_text("before")
    pre = h.snap()
    (u / "data" / "a.txt").write_text("after")
    post = h.snap()
    shutil.rmtree(u / "data")
    btrfs("create", str(u / "data"))
    try:
        report = homefiles.put(pre, post, home=h.home, snapshots=h.snapshots)
        assert report["left"] == {"u/data/a.txt": "changed since"} and not (u / "data" / "a.txt").exists()
    finally:
        btrfs("delete", str(u / "data"))


def test_a_folder_the_turn_renamed_is_renamed_back_and_redo_renames_it_again(h):
    u = h.user
    (u / "Apps" / "todo" / "data").mkdir(parents=True)
    (u / "Apps" / "todo" / "main.qml").write_text("v1")
    (u / "Apps" / "todo" / "data" / "items.json").write_text("[1]")
    pre = h.snap()
    (u / "Apps" / "todo").rename(u / "Apps" / "tasks")
    (u / "Apps" / "tasks" / "main.qml").write_text("v2")
    post = h.snap()
    (u / "Apps" / "tasks" / "data" / "items.json").write_text("[1, 2]")
    number = (u / "Apps" / "tasks").stat().st_ino

    report = homefiles.put(pre, post, home=h.home, snapshots=h.snapshots, since=0)
    assert report["left"] == {} and report["failed"] == {}
    assert (u / "Apps" / "todo").stat().st_ino == number and not (u / "Apps" / "tasks").exists()
    assert (u / "Apps" / "todo" / "main.qml").read_text() == "v1"
    assert (u / "Apps" / "todo" / "data" / "items.json").read_text() == "[1, 2]"

    paths = report["written"] + report["removed"]
    redone = homefiles.put(post, pre, paths, home=h.home, snapshots=h.snapshots, redo=True)
    assert redone["left"] == {} and redone["failed"] == {}
    assert (u / "Apps" / "tasks").stat().st_ino == number and not (u / "Apps" / "todo").exists()
    assert (u / "Apps" / "tasks" / "main.qml").read_text() == "v2"


def test_a_file_you_wrote_that_the_turn_renamed_stays_on_btrfs(h):
    u = h.user
    (u / "Notes").mkdir()
    (u / "Notes" / "day.md").write_text("before\n")
    pre = h.snap()
    with (u / "Notes" / "day.md").open("a") as f:
        f.write("during\n")
    (u / "Notes" / "day.md").rename(u / "Notes" / "standup.md")
    post = h.snap()

    report = homefiles.put(pre, post, leave=["u/Notes/day.md"], home=h.home, snapshots=h.snapshots)
    assert (u / "Notes" / "standup.md").read_text() == "before\nduring\n" and not (u / "Notes" / "day.md").exists()
    assert report["left"] == {"u/Notes/standup.md": "someone else wrote it during the turn"}
    assert report["removed"] == [] and report["failed"] == {}
