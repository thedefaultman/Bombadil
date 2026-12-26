"""The way back from a failed start: the boot menu's count (/etc/grub.d/12_bombadil_recovery) and the
started system's half (bombadil.recovery). The disk, GRUB, snapper and the desktop are stand-ins."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from bombadil import recovery
from bombadil.recovery import GOOD, GOOD_AT, PICTURE, PREV, PREV_AT, TRY, Paths, Recovery

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packaging/bombadil/root"
MENU = PACKAGE / "etc/grub.d/12_bombadil_recovery"
RECOVER = PACKAGE / "usr/lib/initcpio/bombadil/recover"
HOOK = PACKAGE / "usr/lib/initcpio/install/bombadil-recovery"
UNITS = PACKAGE / "usr/lib/systemd/system"


# -- the boot menu ---------------------------------------------------------------------------------------------

STUB_LIB = """
make_system_path_relative_to_its_root () { echo "${TEST_ROOT_PATH:-/@}"; }
prepare_grub_to_access_device () { printf 'insmod btrfs\\ncryptomount -u 0123abcd\\nset root=cryptouuid/0123abcd\\n'; }
"""


def menu_text(tmp_path, kernels=("linux",), **env):
    lib = tmp_path / "grublib"
    lib.mkdir(exist_ok=True)
    boot = tmp_path / "boot"   # what /boot holds as the menu is written
    shutil.rmtree(boot, ignore_errors=True)
    boot.mkdir()
    for name in kernels:
        (boot / f"vmlinuz-{name}").write_text("x")
        (boot / f"initramfs-{name}.img").write_text("x")
    (lib / "grub-mkconfig_lib").write_text(STUB_LIB + f'\nbombadil_boot="{boot}"\n')
    values = {"pkgdatadir": str(lib), "GRUB_DEVICE": "/dev/mapper/root", "GRUB_DEVICE_UUID": "1111-2222",
              "GRUB_CMDLINE_LINUX": "rootflags=subvol=@",
              "GRUB_CMDLINE_LINUX_DEFAULT": "quiet loglevel=3 vt.default_red=0x10,0xd0", "PATH": "/usr/bin:/bin", **env}
    r = subprocess.run(["sh", str(MENU)], env=values, capture_output=True, text=True, check=True)
    return r.stdout


def test_the_menu_script_parses_as_sh():
    subprocess.run(["sh", "-n", str(MENU)], check=True)


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck is not installed")
@pytest.mark.parametrize("script", [MENU, RECOVER, HOOK])
def test_the_shell_scripts_pass_shellcheck(script):
    subprocess.run(["shellcheck", "-x", str(script)], check=True)


@pytest.mark.parametrize("env", [{"TEST_ROOT_PATH": "/"}, {"GRUB_DEVICE": ""}])
def test_the_menu_script_says_nothing_off_an_installed_bombadil_and_never_fails(tmp_path, env):
    assert menu_text(tmp_path, **env) == ""


def test_each_way_back_starts_the_restore_points_own_kernel_and_says_which_one(tmp_path):
    text = menu_text(tmp_path)
    for var, entry in (("bombadil_t1", "bombadil-step"), ("bombadil_t2", "bombadil-step-2"),
                       ("bombadil_good", "bombadil-good"), ("bombadil_prev", "bombadil-prev")):
        block = text.split(f"'{entry}' {{", 1)[1].split("\n  }\n", 1)[0]
        assert f"/@snapshots/${var}/snapshot/boot/vmlinuz-linux root=UUID=1111-2222 rw rootflags=subvol=@" in block
        # With the line that last reached the desktop when there is one, else with what grub.cfg was written with.
        assert "rw rootflags=subvol=@ $bombadil_args bombadil.rollback=" in block
        assert "rw rootflags=subvol=@ quiet loglevel=3 vt.default_red=0x10,0xd0 bombadil.rollback=" in block
        assert f"bombadil.rollback=${var}" in block
        assert f"initrd /@snapshots/${var}/snapshot/boot/initramfs-linux.img" in block
        assert "cryptomount -u 0123abcd" in block
    assert text.count("rootflags=subvol=@") == 10 and "vt.default_red=0x10,0xd0" in text
    # Only the entries GRUB picks by itself say that the computer went back on its own.
    assert text.count("$bombadil_auto") == 4   # each of those two entries has its two kernel lines


def test_the_disk_is_opened_before_a_start_is_counted(tmp_path):
    text = menu_text(tmp_path)
    head = text.split("set bombadil_auto=")[0]
    assert "cryptomount -u 0123abcd" in head
    # The words of the changes are read from inside the disk, once it is open.
    words = "load_env -f /@log/bombadil/boot-menu.env bombadil_l1 bombadil_l2 bombadil_l3"
    assert head.index("cryptomount -u 0123abcd") < head.index(words)
    assert "set root=\"$bombadil_root\"" in text.split("save_env bombadil_try", 1)[1]


def count(tmp_path, text, env, armed=True, grubenv=True, boot=None):
    """Run GRUB's counting part with bash, which is close enough to GRUB's script for this block."""
    block = text.split("set bombadil_auto=", 1)[1].split("\n# A menu entry")[0]
    root = tmp_path / "disk"
    (root / "@/var/lib/bombadil/recovery").mkdir(parents=True, exist_ok=True)
    marker = root / "@/var/lib/bombadil/recovery/armed"
    marker.unlink(missing_ok=True)
    if armed:
        marker.write_text("x")
    shutil.rmtree(root / "@/boot", ignore_errors=True)
    (root / "@/boot").mkdir(parents=True)
    for name, content in ({"vmlinuz-linux": "x", "initramfs-linux.img": "x"} if boot is None else boot).items():
        (root / "@/boot" / name).write_text(content)
    prefix = tmp_path / "prefix"
    prefix.mkdir(exist_ok=True)
    (prefix / "grubenv").unlink(missing_ok=True)
    if grubenv:
        (prefix / "grubenv").write_text("x")
    script = "\n".join([
        # GRUB's `set NAME=VALUE`; bash's own `set` means something else.
        'set() { local kv="$1"; printf -v "${kv%%=*}" %s "${kv#*=}"; }',
        "save_env() { saved=$bombadil_try; }",
        f'prefix="{prefix}"',
        "bombadil_auto=" + block.replace("/@/", f"{root}/@/"),
        'echo "$saved|${default:-}|${timeout_style:-}|${timeout:-}|${bombadil_auto:-}"',
    ])
    r = subprocess.run(["bash", "-c", script], env={"PATH": "/usr/bin:/bin", **env}, capture_output=True, text=True,
                       check=True)
    saved, default, style, timeout, auto = r.stdout.strip().split("|")
    return {"try": saved, "default": default, "style": style, "timeout": timeout, "auto": auto}


def test_the_count_goes_one_menu_then_one_change_back_then_the_last_good_start(tmp_path):
    text = menu_text(tmp_path)
    env = {"bombadil_t1": "41", "bombadil_good": "40"}
    first = count(tmp_path, text, env)
    assert first == {"try": "1", "default": "", "style": "", "timeout": "", "auto": ""}
    second = count(tmp_path, text, {**env, "bombadil_try": "1"})
    assert second == {"try": "2", "default": "", "style": "menu", "timeout": "10", "auto": ""}
    third = count(tmp_path, text, {**env, "bombadil_try": "2"})
    assert third == {"try": "3", "default": "bombadil-step", "style": "menu", "timeout": "10", "auto": "bombadil.auto=1"}
    fourth = count(tmp_path, text, {**env, "bombadil_try": "3"})
    assert fourth == {"try": "4", "default": "bombadil-good", "style": "menu", "timeout": "10", "auto": "bombadil.auto=1"}
    fifth = count(tmp_path, text, {**env, "bombadil_try": "4"})
    assert fifth == {"try": "4", "default": "", "style": "menu", "timeout": "30", "auto": ""}


def test_with_no_change_to_take_back_two_failures_go_straight_to_the_last_good_start(tmp_path):
    third = count(tmp_path, menu_text(tmp_path), {"bombadil_good": "40", "bombadil_try": "2"})
    assert third["default"] == "bombadil-good" and third["try"] == "4" and third["auto"] == "bombadil.auto=1"


def test_with_nothing_to_go_back_to_the_menu_waits_and_picks_nothing(tmp_path):
    third = count(tmp_path, menu_text(tmp_path), {"bombadil_try": "2"})
    assert third == {"try": "4", "default": "", "style": "menu", "timeout": "10", "auto": ""}


@pytest.mark.parametrize("boot", [{}, {"initramfs-linux.img": "x"}, {"vmlinuz-linux": "", "initramfs-linux.img": "x"},
                                  {"vmlinuz-linux": "x"}])
def test_a_kernel_or_start_image_that_is_gone_goes_back_at_the_first_start(tmp_path, boot):
    text, env = menu_text(tmp_path), {"bombadil_t1": "41", "bombadil_good": "40"}
    back = {"try": "3", "default": "bombadil-step", "style": "menu", "timeout": "10", "auto": "bombadil.auto=1"}
    for tried in ({}, {"bombadil_try": "0"}, {"bombadil_try": "1"}, {"bombadil_try": "2"}):
        assert count(tmp_path, text, {**env, **tried}, boot=boot) == back
    # Further on the count goes as it did.
    assert count(tmp_path, text, {**env, "bombadil_try": "3"}, boot=boot)["default"] == "bombadil-good"
    assert count(tmp_path, text, {**env, "bombadil_try": "4"}, boot=boot)["default"] == ""
    # And where nothing counts, nothing goes back.
    assert count(tmp_path, text, env, armed=False, boot=boot)["default"] == ""


def test_only_the_kernels_the_menu_was_written_for_are_missed(tmp_path):
    env = {"bombadil_t1": "41", "bombadil_good": "40"}
    lts = {"vmlinuz-linux-lts": "x", "initramfs-linux-lts.img": "x"}
    # Another kernel in place of Arch's, and the menu written for it: nothing is missing.
    assert count(tmp_path, menu_text(tmp_path, kernels=("linux-lts",)), env, boot=lts)["try"] == "1"
    # With two, one that is left is enough for a start to be tried.
    both = menu_text(tmp_path, kernels=("linux", "linux-lts"))
    assert count(tmp_path, both, env, boot=lts)["try"] == "1"
    assert count(tmp_path, both, env, boot={})["try"] == "3"
    # A menu written where no kernel could be seen says nothing of them.
    none = menu_text(tmp_path, kernels=())
    assert "bombadil_kernel" not in none and count(tmp_path, none, env, boot={})["try"] == "1"


@pytest.mark.parametrize("missing", ["armed", "grubenv"])
def test_nothing_counts_where_nothing_could_set_the_count_back(tmp_path, missing):
    r = count(tmp_path, menu_text(tmp_path), {"bombadil_try": "2", "bombadil_good": "40"},
              armed=missing != "armed", grubenv=missing != "grubenv")
    assert r["try"] == "" and r["default"] == "" and r["auto"] == ""


@pytest.mark.skipif(not shutil.which("grub-script-check"), reason="grub is not installed")
def test_grub_accepts_what_the_menu_script_writes(tmp_path):
    cfg = tmp_path / "out.cfg"
    cfg.write_text(menu_text(tmp_path))
    subprocess.run(["grub-script-check", str(cfg)], check=True)


# -- the started system ------------------------------------------------------------------------------------------

class Machine:
    """A made-up installed system: its folders, GRUB's block, snapper and the desktop."""

    def __init__(self, tmp_path):
        self.root = tmp_path / "root"
        for d in ("efi/grub", ".snapshots", "home/user/.local/state/bombadil", "run/bombadil-recovery",
                  "var/lib/bombadil", "etc/bombadil", "proc/sys/kernel/random"):
            (self.root / d).mkdir(parents=True)
        (self.root / "efi/grub/grub.cfg").write_text("# menu")
        (self.root / "proc/cmdline").write_text("root=UUID=1 rw quiet\n")
        (self.root / "proc/uptime").write_text("500.0 900.0\n")
        (self.root / "proc/sys/kernel/random/boot_id").write_text("boot-1\n")
        self.paths = Paths(self.root, env={})
        self.paths.initrd_ready.write_text("")
        self.env: dict[str, str] | None = {}
        self.written: dict[str, set] = {}   # which block each variable was written into
        self.points: list[dict] = []
        self.next = 1
        self.default_target = "graphical.target"
        self.boot_ok_enabled = True
        self.desktop = "up"
        self.shell_pid = "100"
        self.now = 1_000_000.0
        self.seconds = 0.0
        self.said: list[str] = []
        self.grub_configs = 0
        self.grub_config_fails = False
        self.fsroot = "/@"

    def paths_of(self, number):
        return self.paths.snapshots / str(number) / "snapshot"

    def add_point(self, description, *, date="2026-12-24 18:02:11", bootable=True):
        number = self.next
        self.next += 1
        self.points.append({"number": number, "description": description, "date": date})
        if bootable:
            for f in ("boot/vmlinuz-linux", "boot/initramfs-linux.img", "usr/lib/initcpio/install/bombadil-recovery",
                      "usr/lib/systemd/system/bombadil-boot-ok.service"):
                path = self.paths_of(number) / f
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x")
        return number

    def turn(self, description, changed=True, **row):
        number = self.add_point(f"turn:{self.next}: {description}")
        with self.paths.turns.open("a") as f:
            f.write(json.dumps({"t": self.now, "prompt": description, "snapshot": number, "changed": changed,
                                **row}) + "\n")
        return number

    def numbers(self):
        return [p["number"] for p in self.points]

    def run(self, cmd, **kw):
        done = lambda rc=0, out="": subprocess.CompletedProcess(cmd, rc, out, "")
        if cmd[0] == "grub-editenv":
            if self.env is None:
                return done(1)
            if cmd[2] == "create":
                Path(cmd[1]).write_text("x")
            elif cmd[2] == "list":
                return done(0, "".join(f"{k}={v}\n" for k, v in self.env.items()))
            elif cmd[2] == "set":
                self.env.update(a.split("=", 1) for a in cmd[3:])
                self.written.setdefault(cmd[1], set()).update(a.split("=", 1)[0] for a in cmd[3:])
            else:
                for name in cmd[3:]:
                    self.env.pop(name, None)
            return done()
        if cmd == ["bombadil-grub-config"]:
            self.grub_configs += 1
            return done(1 if self.grub_config_fails else 0)
        if cmd[0] == "findmnt":
            return done(0, self.fsroot + "\n")
        if cmd[0] == "snapper":
            if "list" in cmd:
                return done(0, json.dumps({"root": [{"number": 0, "description": "current"}, *self.points]}))
            if "create" in cmd:
                return done(0, f"{self.add_point(cmd[cmd.index('--description') + 1])}\n")
            number = int(cmd[-1])
            self.points = [p for p in self.points if p["number"] != number]
            return done()
        if cmd[:2] == ["systemctl", "get-default"]:
            return done(0, self.default_target + "\n")
        if cmd[:2] == ["systemctl", "is-enabled"]:
            return done(0 if self.boot_ok_enabled else 1)
        assert cmd[0] == "runuser", cmd
        if "hyprctl" in cmd:
            if cmd[-1] == "monitors":
                return done(0, "[]" if self.desktop == "no-screen" else '[{"name": "eDP-1"}]')
            bar = [{"namespace": "bombadil-bar"}] if self.desktop == "up" else []
            return done(0, json.dumps({"eDP-1": {"levels": {"2": bar}}}))
        if "bombadil" in cmd:
            return done(1 if self.desktop == "no-agent" else 0, '{"type": "status"}')
        return done(0, self.shell_pid + "\n")

    def hyprland(self):
        folder = self.root / "run/user/1000/hypr/abc_1"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "hyprland.lock").write_text("321\nwayland-1\n")
        (folder / ".socket.sock").write_text("")
        (self.root / "proc/321").mkdir(exist_ok=True)

    def recovery(self):
        def sleep(seconds):
            self.seconds += seconds
        return Recovery(self.paths, runner=self.run, clock=lambda: self.seconds, sleep=sleep,
                        now=lambda: self.now, out=self.said.append)


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


def start(machine):
    """One start that works, from the picture to the mark."""
    machine.paths.candidate.unlink(missing_ok=True)
    r = machine.recovery()
    r.early()
    r.mark_good()
    return r


def test_the_first_start_that_works_takes_its_picture_and_marks_it_the_last_good_one(machine):
    start(machine)
    picture = machine.numbers()[0]
    assert machine.points[0]["description"] == PICTURE
    assert machine.env[TRY] == "0" and machine.env[GOOD] == str(picture) and machine.env[GOOD_AT] == "24 Dec 18:02"
    assert PREV not in machine.env and machine.paths.armed.is_file()
    assert not any(k.startswith("bombadil_t") and k != TRY for k in machine.env)


def test_the_marker_is_in_place_before_the_very_first_picture(machine):
    machine.recovery().early()
    assert machine.paths.armed.is_file()


def test_nothing_is_armed_where_the_mark_of_a_good_start_could_never_run(machine):
    machine.boot_ok_enabled = False
    machine.recovery().early()
    assert not machine.paths.armed.exists()


def test_disabling_the_unit_that_marks_starts_stops_the_count_at_the_next_start(machine):
    start(machine)
    machine.boot_ok_enabled = False
    machine.env[TRY] = "2"
    machine.recovery().early()
    assert not machine.paths.armed.exists() and machine.env[TRY] == "0"


def test_off_stays_off_across_starts_until_it_is_turned_on_again(machine, monkeypatch, capsys):
    start(machine)
    monkeypatch.setattr(recovery, "Recovery", lambda: machine.recovery())
    assert recovery.main(["off"]) == 0
    machine.recovery().early()
    assert not machine.paths.armed.exists() and not machine.recovery().enabled()
    assert recovery.main(["on"]) == 0
    machine.recovery().early()
    assert machine.paths.armed.exists()


def test_a_number_left_from_another_set_of_restore_points_is_not_deleted_or_kept(machine):
    start(machine)
    stale = machine.turn("a change")   # a refresh put back: the number names a turn's restore point, not a start
    machine.env[GOOD] = str(stale)
    start(machine)
    assert stale in machine.numbers() and machine.env.get(PREV) != str(stale)


def test_a_start_with_safe_graphics_counts_as_neither_failed_nor_the_last_that_worked(machine):
    start(machine)
    good = machine.env[GOOD]
    machine.turn("a theme that leaves the screen black")
    machine.paths.cmdline.write_text("root=UUID=1 nomodeset bombadil.safe=1\n")
    machine.env[TRY] = "2"
    machine.hyprland()
    machine.recovery().early()
    assert machine.recovery().watch() is False
    assert machine.env[TRY] == "0" and machine.env[GOOD] == good


def test_the_words_of_a_change_are_kept_inside_the_disk_and_not_on_the_efi_partition(machine):
    start(machine)
    machine.turn("delete the holiday photos")
    machine.recovery().note()
    efi, inside = str(machine.paths.grubenv), str(machine.paths.menu_env)
    assert inside.endswith("var/log/bombadil/boot-menu.env")
    assert machine.written[inside] == {"bombadil_l1"} and not machine.written[efi] & set(recovery.WORDS)


def test_no_picture_without_the_unit_in_the_initramfs_that_just_started(machine):
    machine.paths.initrd_ready.unlink()
    machine.recovery().early()
    assert machine.points == [] and not machine.paths.armed.exists()


def test_the_changes_since_the_last_good_start_are_the_menu_newest_first(machine):
    start(machine)
    machine.turn("what is eating my disk", changed=False)
    a = machine.turn('install "nvidia-open" & $HOME')
    b = machine.turn("set up printing")
    c = machine.turn("zoxide")
    d = machine.turn("a theme")
    machine.recovery().note()
    env = machine.env
    assert [env[f"bombadil_t{i}"] for i in (1, 2, 3)] == [str(d), str(c), str(b)]
    assert env["bombadil_l1"] == "a theme" and str(a) not in env.values()
    machine.points = [p for p in machine.points if p["number"] != d]
    machine.recovery().note()
    assert [env[f"bombadil_t{i}"] for i in (1, 2, 3)] == [str(c), str(b), str(a)]
    assert env["bombadil_l3"] == "install nvidia-open & HOME"


def test_a_point_tasks_shared_counts_if_any_of_them_changed_something_or_left_no_row(machine):
    """Tasks that ran together have one restore point, named after the first, and a row each."""
    start(machine)
    shared = machine.add_point("turn:7: a photo tool")
    machine.paths.turns.with_name("stretches.json").write_text(json.dumps({str(shared): [7, 8]}))

    def row(n, changed):
        with machine.paths.turns.open("a") as f:
            f.write(json.dumps({"t": machine.now, "n": n, "prompt": f"task {n}", "snapshot": shared,
                                "changed": changed}) + "\n")

    def offered():
        machine.recovery().note()
        return machine.env.get("bombadil_t1") == str(shared)

    row(7, False)
    assert offered()         # the other left no row: cut off, so what it did is not known
    row(8, False)
    assert not offered()     # neither changed anything
    row(8, True)
    assert offered()         # one did, whichever row is read first


def test_a_restore_point_that_could_not_do_a_way_back_is_not_offered(machine):
    start(machine)
    machine.add_point("turn:5: from before recovery was here", bootable=False)
    machine.recovery().note()
    assert "bombadil_t1" not in machine.env


def test_a_change_an_undo_already_took_back_is_not_offered_again(machine):
    start(machine)
    a = machine.turn("one")
    b = machine.turn("two")
    machine.paths.undo_marker.write_text(json.dumps({"snapshot": b, "what": "two", "boot": None}))
    machine.recovery().note()
    assert machine.env["bombadil_t1"] == str(a) and "bombadil_t2" not in machine.env


def test_the_earlier_good_start_stays_only_when_something_changed_in_between(machine):
    start(machine)
    first = machine.env[GOOD]
    start(machine)   # nothing changed: the newer picture takes the older one's place, which is deleted
    assert PREV not in machine.env and int(first) not in machine.numbers()
    second = machine.env[GOOD]
    machine.turn("install spotify")
    start(machine)
    assert machine.env[PREV] == second and machine.env[PREV_AT] == "24 Dec 18:02" and int(second) in machine.numbers()
    third = machine.env[GOOD]
    machine.turn("install steam")
    start(machine)
    assert machine.env[PREV] == third and int(second) not in machine.numbers()


def test_a_picture_no_start_turned_out_good_for_is_deleted_at_the_next(machine):
    start(machine)
    good = int(machine.env[GOOD])
    machine.recovery().early()    # a start that fails: the picture is taken and never marked
    failed = [p["number"] for p in machine.points if p["number"] != good]
    machine.recovery().early()
    assert failed[0] not in machine.numbers() and good in machine.numbers()


def test_pictures_are_kept_when_grubs_block_cannot_be_read(machine):
    start(machine)
    good = int(machine.env[GOOD])
    machine.env = None
    machine.recovery().early()
    assert good in machine.numbers()


def test_a_way_back_is_told_to_the_person_and_the_next_undo_goes_further(machine):
    start(machine)
    machine.turn("set up printing")
    broke = machine.turn("install nvidia-open")
    machine.recovery().note()
    machine.paths.rolled_back.write_text(f"n={broke}\nauto=1\nok=1\n")
    machine.recovery().early()
    note = json.loads(machine.paths.note.read_text())
    assert note["ok"] and note["auto"] and note["kind"] == "change" and note["label"] == "install nvidia-open"
    assert note["snapshot"] == broke and note["id"] == "boot-1" and note["undone"] == ["install nvidia-open"]
    assert recovery.note_line(note) == ("Bombadil did not start, so it went back to before “install nvidia-open”. "
                                        "Your files stayed as they are.")
    assert json.loads(machine.paths.undo_marker.read_text())["snapshot"] == broke
    assert not machine.paths.rolled_back.exists()


def test_going_to_the_last_good_start_names_when_it_was(machine):
    start(machine)
    good = machine.env[GOOD]
    machine.turn("install nvidia-open")
    machine.paths.rolled_back.write_text(f"n={good}\nauto=0\nok=1\n")
    machine.recovery().early()
    note = json.loads(machine.paths.note.read_text())
    assert note["kind"] == "start" and note["when"] == "24 Dec 18:02" and note["undone"] == ["install nvidia-open"]
    assert recovery.note_line(note) == ("Bombadil went back to how it was when it last started, 24 Dec 18:02. "
                                        "Your files stayed as they are.")


def test_a_way_back_that_failed_says_so_and_leaves_undo_alone(machine):
    start(machine)
    machine.paths.rolled_back.write_text("n=99\nauto=1\nok=0\n")
    machine.recovery().early()
    note = json.loads(machine.paths.note.read_text())
    assert not note["ok"] and "did not work" in recovery.note_line(note) and not machine.paths.undo_marker.exists()


@pytest.mark.parametrize("description, label", [
    ("turn:12: install docker", "install docker"),
    ("turn: remote: fix the build", "remote: fix the build"),
    ('turn:1: say "hi" to $USER `now` {x} # = y\n\t', "say hi to USER now x y"),
    ("turn:1: instala o leitor de música", "instala o leitor de musica"),
    ("turn:1: " + "a" * 60, "a" * 40),
    ("turn:1: ", "the last change"),
])
def test_a_label_for_the_boot_menu_is_plain_and_short(description, label):
    assert recovery.menu_label(description) == label


def test_the_watch_marks_a_start_that_stays_up(machine):
    machine.hyprland()
    r = machine.recovery()
    r.early()
    assert r.watch() is True and machine.env[GOOD] and machine.seconds >= recovery.STABLE_SECONDS


def test_the_watch_waits_longer_when_there_is_no_screen_to_draw_on(machine):
    machine.hyprland()
    machine.desktop = "no-screen"
    r = machine.recovery()
    r.early()
    assert r.watch() is True and machine.seconds >= recovery.NO_SCREEN_STABLE_SECONDS


@pytest.mark.parametrize("desktop", ["no-bar", "no-agent"])
def test_a_desktop_without_its_bar_or_its_daemon_is_not_a_start_that_worked(machine, desktop):
    machine.hyprland()
    machine.desktop = desktop
    r = machine.recovery()
    r.early()
    assert r.watch(wait=120) is False
    assert GOOD not in machine.env and machine.said[-1].startswith("The desktop did not come up")


def test_a_bar_that_keeps_restarting_is_not_up(machine):
    machine.hyprland()
    pids = iter(range(200, 10000))
    real = machine.run

    def run(cmd, **kw):
        if "bombadil-shell" in cmd:
            machine.shell_pid = str(next(pids))
        return real(cmd, **kw)

    machine.run = run
    r = machine.recovery()
    r.early()
    assert r.watch(wait=120) is False


def test_no_desktop_without_a_running_hyprland(machine):
    machine.hyprland()
    (machine.root / "proc/321").rmdir()
    assert machine.recovery().watch(wait=60) is False


@pytest.mark.parametrize("cmdline, target", [("root=x systemd.unit=rescue.target", "graphical.target"),
                                             ("root=x", "multi-user.target"), ("root=x 3", "graphical.target")])
def test_a_start_that_was_not_meant_to_reach_the_desktop_is_not_a_failed_one(machine, cmdline, target):
    machine.paths.cmdline.write_text(cmdline)
    machine.default_target = target
    machine.env[TRY] = "1"
    assert machine.recovery().watch() is False and machine.env[TRY] == "0"


@pytest.mark.parametrize("uptime, before, after, cmdline", [
    ("12.0", "2", "1", "root=x"), ("12.0", "1", "0", "root=x"), ("45.0", "2", "2", "root=x"),
    # A start that went back begins the count again, or one quick restart would take another change back.
    ("12.0", "3", "0", "root=x bombadil.rollback=41 bombadil.auto=1"), ("12.0", "2", "0", "root=x bombadil.rollback=41"),
    ("45.0", "3", "3", "root=x bombadil.rollback=41")])
def test_a_shutdown_on_purpose_soon_after_power_on_is_not_counted(machine, uptime, before, after, cmdline):
    machine.paths.grubenv.write_text("x")
    machine.paths.uptime.write_text(f"{uptime} 1.0")
    machine.paths.cmdline.write_text(cmdline)
    machine.env[TRY] = before
    machine.recovery().forgive()
    assert machine.env[TRY] == after


def test_recovery_can_be_turned_off_and_then_nothing_counts(machine):
    start(machine)
    machine.turn("x")
    machine.recovery().note()
    (machine.root / "etc/bombadil/config.toml").write_text('provider = "claude"\nrecovery = false\n')
    assert machine.recovery().watch() is False
    assert not machine.paths.armed.exists() and machine.env[TRY] == "0"
    assert GOOD not in machine.env and "bombadil_t1" not in machine.env
    machine.points.clear()
    machine.recovery().early()
    assert machine.points == []


def test_the_person_can_turn_it_back_on_in_their_own_config(machine):
    (machine.root / "etc/bombadil/config.toml").write_text("recovery = false\n")
    user = machine.root / "home/user/.config/bombadil"
    user.mkdir(parents=True)
    (user / "config.toml").write_text("recovery = true\n")
    assert machine.recovery().enabled()


def test_off_an_installed_system_nothing_happens(tmp_path):
    r = Recovery(Paths(tmp_path, env={}), runner=lambda *a, **k: pytest.fail("ran a command"))
    r.early()
    assert r.watch() is False


def test_grubs_block_holds_every_variable_at_once(machine):
    start(machine)
    for i in range(8):
        machine.turn("a very long request about something that goes on and on " + str(i))
    start(machine)
    machine.turn("one more long request about something that goes on and on and on")
    machine.recovery().note()
    size = sum(len(f"{k}={v}\n".encode()) for k, v in machine.env.items())
    assert size < 700   # the block is 1024 bytes, shared with GRUB's header


# -- the units ---------------------------------------------------------------------------------------------------

def test_the_units_run_only_on_an_installed_system(tmp_path):
    for name in ("bombadil-boot-snapshot.service", "bombadil-boot-ok.service", "bombadil-restore-points.path"):
        text = (UNITS / name).read_text()
        assert "ConditionPathExists=!/run/archiso" in text and "ConditionPathIsMountPoint=/efi" in text
    enabled = (PACKAGE / "usr/share/bombadil/enable.system").read_text()
    for name in ("bombadil-boot-snapshot.service", "bombadil-boot-ok.service"):
        assert name in enabled and "WantedBy=multi-user.target" in (UNITS / name).read_text()
    # The watch of turns and restore points comes with the unit that marks starts, not on its own.
    assert "Wants=bombadil-restore-points.path" in (UNITS / "bombadil-boot-ok.service").read_text()
    assert "[Install]" not in (UNITS / "bombadil-restore-points.path").read_text()
    assert "Before=greetd.service" in (UNITS / "bombadil-boot-snapshot.service").read_text()
    assert "StartLimitIntervalSec=0" in (UNITS / "bombadil-restore-points.service").read_text()


def test_the_initramfs_gets_the_swap_and_its_drop_in_adds_the_hook_after_the_installers():
    hook = HOOK.read_text()
    assert "/usr/bin/bombadil-rollback" in hook and "initrd.target.wants/bombadil-rollback.service" in hook
    conf = PACKAGE / "etc/mkinitcpio.conf.d/zz-bombadil-recovery.conf"
    assert "HOOKS+=(bombadil-recovery)" in conf.read_text() and conf.name > "bombadil.conf"
    unit = (PACKAGE / "usr/lib/initcpio/bombadil/bombadil-rollback.service").read_text()
    assert "Before=sysroot.mount" in unit and "ConditionKernelCommandLine" not in unit


def test_the_initramfs_script_names_the_restore_point_and_always_lets_the_start_go_on(tmp_path):
    """Run with a stand-in kernel line, /run and rollback."""
    run = tmp_path / "run"
    cmdline = tmp_path / "cmdline"
    called = tmp_path / "called"
    shims = tmp_path / "shims"
    shims.mkdir()
    rollback = shims / "bombadil-rollback"
    rollback.write_text(f'#!/usr/bin/env bash\necho "$@" >"{called}"\n[[ "${{@: -1}}" != 99 ]]\n')
    rollback.chmod(0o755)
    disk = tmp_path / "disk"
    disk.write_text("")
    script = (RECOVER.read_text()
              .replace("/proc/cmdline", str(cmdline))
              .replace("/run/bombadil-recovery", str(run))
              .replace("/usr/lib/bombadil/bombadil-rollback", str(rollback))
              .replace("export TMPDIR=/run", f"export TMPDIR={tmp_path}"))
    def go(line):
        cmdline.write_text(line + "\n")
        called.unlink(missing_ok=True)
        (run / "rolled-back").unlink(missing_ok=True)
        r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stderr
        return (run / "rolled-back").read_text() if (run / "rolled-back").exists() else None

    assert go("root=/dev/mapper/root rw quiet") is None and not called.exists()
    assert (run / "initrd-ready").exists()
    assert go(f"root={disk} rw bombadil.rollback=12 bombadil.auto=1") == "n=12\nauto=1\nok=1\n"
    assert called.read_text().split() == ["--device", str(disk), "--way-back", "12"]
    assert go(f"root={disk} rw bombadil.rollback=99") == "n=99\nauto=0\nok=0\n"
    assert go(f"root={disk} rw bombadil.rollback=; rm -rf /") is None


def test_the_kernel_line_of_a_start_that_worked_is_what_the_ways_back_boot_with(machine):
    machine.paths.cmdline.write_text(
        "BOOT_IMAGE=/@/boot/vmlinuz-linux root=UUID=1 rw rootflags=subvol=@ rd.luks.name=abc=root quiet "
        "vt.default_red=0x10,0xd0 bombadil.rollback=4 bombadil.auto=1 bombadil.smoke=recover\n")
    start(machine)
    assert machine.env["bombadil_args"] == "rd.luks.name=abc=root quiet vt.default_red=0x10,0xd0 bombadil.smoke=recover"
    assert machine.written[str(machine.paths.args_env)] == {"bombadil_args"}
    # A line GRUB could not split into its words again is not kept, and the old one goes with it.
    machine.paths.cmdline.write_text('root=UUID=1 rw acpi_osi="Windows 2015" quiet\n')
    start(machine)
    assert "bombadil_args" not in machine.env


def test_a_start_with_safe_graphics_does_not_change_the_kept_kernel_line(machine):
    machine.hyprland()
    start(machine)
    machine.paths.cmdline.write_text("root=UUID=1 rw quiet nomodeset bombadil.safe=1\n")
    r = machine.recovery()
    r.early()
    assert r.watch() is False and machine.env["bombadil_args"] == "quiet"


def test_a_swapped_in_root_writes_the_boot_menu_once_the_start_has_gone_on(machine):
    machine.hyprland()
    start(machine)
    assert machine.grub_configs == 0
    machine.paths.menu_due.write_text("")            # bombadil-rollback leaves it in the root it puts in
    machine.recovery().early()
    assert machine.grub_configs == 0                 # the desktop waits for this one, which is stopped after 30 s
    machine.fsroot = "/@.undone-20261224-180211"     # after an undo, / is the root that was put away
    machine.recovery().watch()
    assert machine.grub_configs == 0 and machine.paths.menu_due.is_file()
    machine.fsroot, machine.grub_config_fails = "/@", True
    machine.desktop = "no"
    machine.recovery().watch()                       # whether or not the desktop comes up
    assert machine.grub_configs == 1 and machine.paths.menu_due.is_file()
    machine.grub_config_fails, machine.desktop = False, "up"
    assert machine.recovery().watch() is True        # asked again until it has worked
    assert machine.grub_configs == 2 and not machine.paths.menu_due.exists()
    machine.recovery().watch()
    assert machine.grub_configs == 2


def test_the_menu_is_written_with_the_automatic_way_back_off(machine):
    start(machine)
    machine.paths.menu_due.write_text("")
    machine.paths.switched_off.parent.mkdir(parents=True, exist_ok=True)
    machine.paths.switched_off.write_text("off\n")
    assert machine.recovery().watch() is False
    assert machine.grub_configs == 1 and not machine.paths.menu_due.exists()


def test_after_a_way_back_the_earlier_good_start_is_not_lost_to_what_was_taken_back(machine):
    start(machine)
    first = machine.env[GOOD]
    machine.turn("install one")
    start(machine)
    good = machine.env[GOOD]
    broke = machine.turn("install two")
    machine.recovery().note()
    machine.paths.rolled_back.write_text(f"n={broke}\nauto=1\nok=1\n")
    start(machine)
    # The system now is the one of the last good start: the earlier one stays the earlier one.
    assert machine.env[PREV] == first and int(first) in machine.numbers() and int(good) not in machine.numbers()


def test_a_routines_own_command_counts_as_a_change_whatever_the_narrator_made_of_it(machine):
    start(machine)
    machine.turn("install gimp")
    machine.turn("!~/bin/update.sh", changed=False, routine="routine-update", provider="shell", undo=False)
    machine.turn("!ls", changed=False, provider="shell")
    machine.recovery().note()
    assert machine.env["bombadil_l1"] == "!~/bin/update.sh" and machine.env["bombadil_l2"] == "install gimp"
    assert "bombadil_t3" not in machine.env


def test_a_row_from_before_a_refresh_is_not_the_row_of_a_new_restore_point(machine):
    start(machine)
    # The turns are counted on over a refresh; the restore points are numbered from one again.
    with machine.paths.turns.open("a") as f:
        f.write(json.dumps({"n": 3, "prompt": "an old ask", "snapshot": machine.next, "changed": False}) + "\n")
        f.write(json.dumps({"n": 4, "prompt": "another old ask", "snapshot": machine.next + 1, "changed": True}) + "\n")
    cut_off = machine.add_point("turn:41: install docker")   # no row of its own: the start died under it
    machine.recovery().note()
    assert machine.env["bombadil_t1"] == str(cut_off)
    machine.paths.rolled_back.write_text(f"n={cut_off}\nauto=1\nok=1\n")
    machine.recovery().early()
    note = json.loads(machine.paths.note.read_text())
    assert note["undone"] == ["install docker"] and [t for t, _ in note["turns"]] == [41]


def test_the_note_names_the_turns_and_the_routines_that_were_taken_back(machine):
    start(machine)
    good = machine.env[GOOD]
    machine.turn("set up printing", n=2)
    machine.turn("update the computer", n=3, routine="routine-update", provider="claude", undo=True)
    machine.turn("tidy downloads", n=4, routine="routine-tidy", provider="claude", undo=False)
    machine.turn("look around", n=5, changed=False)
    machine.turn("back up", n=6, routine="routine-backup", provider="shell", changed=False)
    machine.turn("clear the cache", n=7, routine="routine-cache", provider="claude", undo=False, irreversible=True,
                 changed=False)          # `git push --force` leaves nothing the narrator says was done
    machine.paths.rolled_back.write_text(f"n={good}\nauto=1\nok=1\n")
    machine.recovery().early()
    note = json.loads(machine.paths.note.read_text())
    assert note["routines"] == ["routine-backup", "routine-cache", "routine-update"]
    # Every turn since, also the one that changed nothing: what it set up may still redo a change.
    assert [turn for turn, _ in note["turns"]] == [2, 3, 4, 5, 6, 7]
    assert all(isinstance(at, float) for _, at in note["turns"])
    assert "look around" not in note["undone"]


def test_the_desktop_coming_up_says_the_root_a_way_back_put_in_has_been_tried(machine):
    machine.hyprland()
    machine.paths.state.mkdir(parents=True, exist_ok=True)
    machine.paths.untried.write_text("")
    r = machine.recovery()
    r.early()
    assert r.watch() is True and not machine.paths.untried.exists()
