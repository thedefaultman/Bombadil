"""The disk's recovery key: where it waits, what reads it, and that it leaves no trace once saved."""

import json
import shutil
import stat
import subprocess

import pytest

from bombadil import recovery_key
from bombadil.recovery_key import Paths, RecoveryKey

KEY = "-".join(["cbdefghi"] * 7 + ["jklnrtuv"])
NEW = "-".join(["vutrnlkj"] * 8)


class Disk:
    def __init__(self, tmp_path, *, encrypted=True):
        self.root = tmp_path
        (self.root / "etc/cryptsetup-keys.d").mkdir(parents=True)
        (self.root / "var/lib/bombadil").mkdir(parents=True)
        if encrypted:
            (self.root / "etc/crypttab").write_text("root\tUUID=aaaa-bbbb\t/etc/cryptsetup-keys.d/root.key\tluks\n")
            (self.root / "etc/cryptsetup-keys.d/root.key").write_text("k")
        self.paths = Paths(self.root)
        self.ran: list[tuple[list[str], str]] = []
        self.code = 0

    def run(self, cmd, **kw):
        self.ran.append((cmd, kw.get("input", "")))
        if cmd[0] == "qrencode":
            return subprocess.CompletedProcess(cmd, 0, "##  ##\n    ##\n", "")
        return subprocess.CompletedProcess(cmd, self.code, f"A secret key was written:\n\n    {NEW}\n", "no such slot")

    def keys(self):
        return RecoveryKey(self.paths, self.run)


@pytest.fixture
def disk(tmp_path):
    return Disk(tmp_path)


def keep(disk, key=KEY):
    disk.paths.key.parent.mkdir(parents=True, exist_ok=True)
    disk.paths.key.write_text(key + "\n")


def test_the_key_waits_until_it_is_saved_and_then_nothing_holds_it(disk):
    keep(disk)
    assert disk.keys().status() == {"encrypted": True, "pending": True}
    shown = disk.keys().show()
    assert shown == {"key": KEY, "qr": ["101", "001"]}
    disk.keys().saved()
    assert disk.keys().status() == {"encrypted": True, "pending": False} and disk.keys().show() == {}


def test_the_key_goes_to_qrencode_on_standard_input_and_never_on_a_command_line(disk):
    keep(disk)
    disk.keys().show()
    assert all(KEY not in " ".join(cmd) for cmd, _ in disk.ran)
    assert disk.ran[-1][1] == KEY


def test_an_earlier_installers_key_moves_out_of_the_system_before_it_is_read(disk):
    old = disk.root / "var/lib/bombadil/recovery-key"
    old.write_text(KEY + "\n")
    assert disk.keys().show()["key"] == KEY
    assert not old.exists() and disk.paths.key.read_text().strip() == KEY
    assert stat.S_IMODE(disk.paths.key.stat().st_mode) == 0o600
    assert stat.S_IMODE(disk.paths.key.parent.stat().st_mode) == 0o700


def test_a_file_that_holds_no_key_offers_none(disk):
    keep(disk, "not a key")
    assert disk.keys().show() == {} and disk.keys().status()["pending"] is False


def test_a_new_key_replaces_the_old_one_with_the_disks_own_key_file(disk):
    keep(disk)
    assert disk.keys().new() == {"key": NEW, "qr": ["101", "001"]}
    cmd = disk.ran[0][0]
    assert cmd[0] == "systemd-cryptenroll" and "--wipe-slot=recovery" in cmd and "--recovery-key" in cmd
    assert any(a.startswith("--unlock-key-file=") and a.endswith("root.key") for a in cmd)
    assert cmd[-1] == "/dev/disk/by-uuid/aaaa-bbbb"
    assert disk.paths.key.read_text().strip() == NEW


def test_a_new_key_that_could_not_be_made_keeps_the_old_one_and_says_why(disk):
    keep(disk)
    disk.code = 1
    with pytest.raises(RuntimeError, match="no such slot"):
        disk.keys().new()
    assert disk.paths.key.read_text().strip() == KEY


def test_a_disk_that_is_not_encrypted_has_no_key(tmp_path):
    disk = Disk(tmp_path, encrypted=False)
    assert disk.keys().status() == {"encrypted": False, "pending": False}
    with pytest.raises(RuntimeError, match="not encrypted"):
        disk.keys().new()


def test_the_command_prints_json_and_says_usage(tmp_path, monkeypatch, capsys):
    disk = Disk(tmp_path)
    keep(disk)
    monkeypatch.setenv("BOMBADIL_KEY_ROOT", str(tmp_path))
    assert recovery_key.main(["status"]) == 0 and json.loads(capsys.readouterr().out)["pending"] is True
    assert recovery_key.main(["saved"]) == 0 and recovery_key.main(["show"]) == 0
    assert capsys.readouterr().out.strip() == "{}"
    assert recovery_key.main([]) == 2 and recovery_key.main(["print"]) == 2


@pytest.mark.skipif(not shutil.which("qrencode"), reason="qrencode is not installed")
def test_the_real_qrencode_gives_a_square_picture_with_three_finder_corners():
    rows = RecoveryKey(Paths("/nonexistent")).qr(KEY)
    size = len(rows)
    assert size >= 25 and all(len(r) == size and set(r) <= {"0", "1"} for r in rows)
    finder = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
    for y, x in ((0, 0), (0, size - 7), (size - 7, 0)):
        assert [row[x:x + 7] for row in rows[y:y + 7]] == finder
