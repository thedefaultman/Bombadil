"""The installer and the undo script, run as sourced functions against temporary folders.

Nothing here needs a disk: what needs one (partitioning, btrfs, LUKS, GRUB) is tested in a VM by
scripts/test-vm.sh. These tests hold the decisions that are plain shell: what is refused, what a
file is given, what a refresh keeps and what it never replaces.
"""

import contextlib
import json
import os
import pty
import re
import select
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path

import fake_sys
import pytest
from payload import PAYLOAD

from bombadil import procs

ROOT = Path(__file__).resolve().parent.parent
BIN = PAYLOAD / "usr/bin"
INSTALL = BIN / "bombadil-install"
ROLLBACK = BIN / "bombadil-rollback"
GRUB_CONFIG = BIN / "bombadil-grub-config"
SAFE_GRAPHICS = PAYLOAD / "etc/grub.d/11_bombadil_safe_graphics"


def sh(script: str, *, env: dict | None = None, path_first: Path | None = None, check: bool = True,
       input: str | None = None):
    """Run bash with the installer sourced (its `run` does not start), then `script`."""
    full = {
        "PATH": f"{path_first}:/usr/bin:/bin" if path_first else "/usr/bin:/bin",
        "BOMBADIL_SRC": str(ROOT / "src"),
        "BOMBADIL_CARRY_LIST": str(ROOT / "install/carry.list"),
        "HOME": "/nonexistent",
        **(env or {}),
    }
    return subprocess.run(["bash", "-c", f'source "{INSTALL}"\n{script}'], env=full, capture_output=True,
                          text=True, check=check, input=input)


def shim(directory: Path, name: str, body: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    f = directory / name
    f.write_text("#!/usr/bin/env bash\n" + body + "\n")
    f.chmod(f.stat().st_mode | stat.S_IXUSR)


# -- the scripts themselves ------------------------------------------------------------------------------

@pytest.mark.parametrize("script", [INSTALL, ROLLBACK, GRUB_CONFIG, SAFE_GRAPHICS])
def test_the_scripts_parse(script):
    subprocess.run(["bash", "-n", str(script)], check=True)


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck is not installed")
@pytest.mark.parametrize("script", [INSTALL, ROLLBACK, GRUB_CONFIG, SAFE_GRAPHICS])
def test_the_scripts_pass_shellcheck(script):
    subprocess.run(["shellcheck", "-x", str(script)], check=True)


def test_run_with_nothing_to_do_says_how_to_use_it_and_changes_nothing():
    r = subprocess.run(["bash", str(INSTALL)], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "BOMBADIL_INSTALL_LOG": "/dev/null"})
    assert r.returncode == 2 and "bombadil-install --plan FILE" in r.stdout + r.stderr


def test_a_second_disk_or_a_stray_argument_is_refused():
    r = sh("parse_args /dev/vda /dev/vdb", check=False)
    assert r.returncode != 0 and "one disk at a time" in r.stderr
    r = sh("parse_args /dev/vda --wipe-everything", check=False)
    assert r.returncode != 0 and "unknown argument" in r.stderr


def test_a_bad_plan_stops_before_anything_else(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"disk": "/dev/vda", "password": "hunter2"}))
    r = sh(f"parse_args --plan {plan}; load_plan", check=False)
    assert r.returncode == 2 and "install plan:" in r.stderr and "hunter2" not in r.stdout + r.stderr


# -- the password -----------------------------------------------------------------------------------------

def test_the_password_comes_from_the_descriptor_and_turns_encryption_on():
    r = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(echo "correct horse"); '
           'echo "$encrypt|$password"')
    assert r.stdout.strip() == "yes|correct horse"


def test_no_password_means_no_encryption_and_an_encrypted_plan_without_one_is_refused(tmp_path):
    r = sh("parse_args /dev/vda; load_plan; read_password; echo \"$encrypt\"")
    assert r.stdout.strip() == "no"
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"disk": "/dev/vda", "encrypt": True}))
    r = sh(f"parse_args --plan {plan}; load_plan; read_password", check=False)
    assert r.returncode != 0 and "needs a password" in r.stderr


def test_an_empty_password_or_a_bad_descriptor_is_refused():
    r = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(echo "")', check=False)
    assert r.returncode != 0 and "empty" in r.stderr
    r = sh("parse_args /dev/vda --password-fd abc; load_plan; read_password", check=False)
    assert r.returncode != 0 and "file descriptor" in r.stderr


# -- what the machine is ------------------------------------------------------------------------------------

def test_the_usb_stick_is_found_from_the_kernel_command_line(tmp_path):
    cmdline = tmp_path / "cmdline"
    shims = tmp_path / "shims"
    shim(shims, "blkid", '[[ "$1 $2" == "-U 2026-09-30-12-00-00-00" ]] && echo /dev/sdb1 || exit 2')
    shim(shims, "lsblk", 'echo sdb')
    cmdline.write_text("BOOT_IMAGE=/vmlinuz archisobasedir=arch archisosearchuuid=2026-09-30-12-00-00-00 quiet\n")
    env = {"BOMBADIL_CMDLINE_FILE": str(cmdline)}
    assert sh("stick_disk", env=env, path_first=shims).stdout.strip() == "/dev/sdb"
    # A CD drive has no disk above the volume.
    shim(shims, "lsblk", "true")
    assert sh("stick_disk", env=env, path_first=shims).stdout.strip() == "/dev/sdb1"
    # A stick taken out after it was copied to memory is not in the way.
    shim(shims, "blkid", "exit 2")
    assert sh("stick_disk", env=env, path_first=shims).stdout.strip() == ""
    cmdline.write_text("BOOT_IMAGE=/vmlinuz quiet\n")
    assert sh("stick_disk", env=env, path_first=shims).stdout.strip() == ""


def test_the_newest_kernel_is_the_one_that_is_installed(tmp_path):
    mods = tmp_path / "modules"
    for v in ("6.9.1-arch1-1", "6.10.2-arch1-1", "6.9.10-arch1-1"):
        (mods / v).mkdir(parents=True)
        (mods / v / "vmlinuz").write_text("k")
    assert sh("newest_kernel", env={"BOMBADIL_MODULES": str(mods)}).stdout.strip().endswith("6.10.2-arch1-1/vmlinuz")
    empty = tmp_path / "none"
    empty.mkdir()
    assert sh("newest_kernel", env={"BOMBADIL_MODULES": str(empty)}, check=False).returncode != 0


# -- GRUB -----------------------------------------------------------------------------------------------------

ARCH_GRUB_DEFAULTS = """\
# GRUB boot loader configuration

GRUB_DEFAULT=0
GRUB_TIMEOUT=5
GRUB_DISTRIBUTOR="Arch"
GRUB_CMDLINE_LINUX_DEFAULT="loglevel=3 quiet"
GRUB_CMDLINE_LINUX=""

# Uncomment to use basic console
#GRUB_TERMINAL_INPUT=console

# Uncomment to disable graphical terminal
#GRUB_TERMINAL_OUTPUT=console
GRUB_TIMEOUT_STYLE=menu
"""


def grub_lines(tmp_path, defaults: str, *, encrypt: str = "no", env: dict | None = None) -> list[str]:
    grub = tmp_path / "grub"
    grub.write_text(defaults)
    sh(f'encrypt={encrypt}; grub_defaults "{grub}"', env=env)
    return grub.read_text().splitlines()


def test_grub_boots_straight_in_with_the_menu_one_esc_away(tmp_path):
    lines = grub_lines(tmp_path, ARCH_GRUB_DEFAULTS)
    for want in ("GRUB_TIMEOUT_STYLE=hidden", "GRUB_TIMEOUT=1", "GRUB_TERMINAL_OUTPUT=console",
                 'GRUB_DISTRIBUTOR="Bombadil"'):
        assert lines.count(want) == 1
    assert "GRUB_TIMEOUT=5" not in lines and "GRUB_TIMEOUT_STYLE=menu" not in lines
    assert 'GRUB_CMDLINE_LINUX_DEFAULT="loglevel=3 quiet"' in lines and "#GRUB_TERMINAL_INPUT=console" in lines
    assert not [ln for ln in lines if "CRYPTODISK" in ln]


def test_grub_settings_missing_from_the_defaults_are_added(tmp_path):
    lines = grub_lines(tmp_path, "GRUB_DEFAULT=0\n")
    assert lines[0] == "GRUB_DEFAULT=0"
    assert {"GRUB_TIMEOUT_STYLE=hidden", "GRUB_TIMEOUT=1", "GRUB_TERMINAL_OUTPUT=console"} <= set(lines[1:])


def test_grub_is_set_up_twice_with_the_same_result(tmp_path):
    once = grub_lines(tmp_path, ARCH_GRUB_DEFAULTS, encrypt="yes")
    grub = tmp_path / "grub"
    sh(f'encrypt=yes; grub_defaults "{grub}"')
    assert grub.read_text().splitlines() == once


def test_an_encrypted_disk_lets_grub_open_it(tmp_path):
    assert grub_lines(tmp_path, ARCH_GRUB_DEFAULTS, encrypt="yes").count("GRUB_ENABLE_CRYPTODISK=y") == 1


def test_a_test_install_can_show_grub_on_the_serial_line_and_add_kernel_arguments(tmp_path):
    lines = grub_lines(tmp_path, ARCH_GRUB_DEFAULTS, env={
        "BOMBADIL_INSTALL_GRUB_SERIAL": "1", "BOMBADIL_INSTALL_CMDLINE": "bombadil.smoke=layout"})
    assert 'GRUB_TERMINAL_OUTPUT="console serial"' in lines
    assert 'GRUB_CMDLINE_LINUX_DEFAULT="bombadil.smoke=layout loglevel=3 quiet"' in lines


# What grub-mkconfig writes for one kernel on Arch (10_linux), trimmed: the two echo lines are the ones cut.
GENERATED_GRUB_CFG = """\
menuentry 'Bombadil' --class arch {
\tload_video
\tinsmod gzio
\techo\t'Loading Linux linux ...'
\tlinux\t/boot/vmlinuz-linux root=UUID=abc rw quiet
\techo\t'Loading initial ramdisk ...'
\tinitrd\t/boot/amd-ucode.img /boot/initramfs-linux.img
}
if [ "$grub_platform" = "efi" ]; then
\techo "Loading is not what this line says"
\tfwsetup --is-supported
fi
"""


def test_the_loading_lines_are_cut_from_grub_cfg_and_nothing_else(tmp_path):
    shims = tmp_path / "shims"
    cfg = tmp_path / "grub.cfg"
    # The shim stands in for grub-mkconfig: it writes the file named after -o, and notes the locale it ran in.
    shim(shims, "grub-mkconfig", f'[[ "$1" == -o ]] || exit 3\necho "$LC_ALL" >"{tmp_path}/locale"\n'
         f'cat >"$2" <<\'EOF\'\n{GENERATED_GRUB_CFG}EOF')
    r = subprocess.run(["bash", str(GRUB_CONFIG)], capture_output=True, text=True,
                       env={"PATH": f"{shims}:/usr/bin:/bin", "BOMBADIL_GRUB_CFG": str(cfg), "LC_ALL": "de_DE.UTF-8"})
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "locale").read_text().strip() == "C"   # the text the cut looks for is the English one
    text = cfg.read_text()
    assert "Loading Linux" not in text and "Loading initial ramdisk" not in text
    assert len(text.splitlines()) == len(GENERATED_GRUB_CFG.splitlines()) - 2
    for kept in ("linux\t/boot/vmlinuz-linux", "initrd\t/boot/amd-ucode.img", "load_video", "Loading is not what",
                 "fwsetup --is-supported"):
        assert kept in text, kept


def test_a_failed_grub_mkconfig_is_not_covered_up(tmp_path):
    shims = tmp_path / "shims"
    shim(shims, "grub-mkconfig", "exit 1")
    r = subprocess.run(["bash", str(GRUB_CONFIG)], capture_output=True, text=True,
                       env={"PATH": f"{shims}:/usr/bin:/bin", "BOMBADIL_GRUB_CFG": str(tmp_path / "grub.cfg")})
    assert r.returncode != 0


def test_the_installer_writes_grub_cfg_with_the_script_that_cuts_the_loading_lines():
    boot = sh("declare -f boot").stdout
    assert "bombadil-grub-config" in boot and "grub-mkconfig" not in boot


def theme_target(tmp_path, *, font_works: bool = True):
    """A target tree, and the shell that stands in for the chroot: fc-match finds a font file and grub-mkfont
    writes the .pf2 named after -o inside the target (or fails)."""
    target = tmp_path / "target"
    target.mkdir()
    chroot = (
        'chroot_run() { local cmd=$1; shift; case $cmd in\n'
        '  fc-match) echo /usr/share/fonts/inter/Inter-Regular.ttf;;\n'
        '  grub-mkfont) [[ "$1 $2" == "-s 16" && "$3" == -o ]] || return 2; '
        + ('printf pf2 >"$target$4";;\n' if font_works else 'return 1;;\n') +
        '  *) return 9;; esac; }\n')
    return target, chroot


def test_grub_gets_the_mark_and_a_font_for_its_password_screen(tmp_path):
    target, chroot = theme_target(tmp_path)
    r = sh(f'{chroot}target="{target}"; grub_theme', env={"BOMBADIL_SHARE": str(ROOT / "share")})
    assert r.returncode == 0 and "Note:" not in r.stdout
    theme = target / "efi/grub/themes/bombadil"
    assert sorted(p.name for p in theme.iterdir()) == ["background.png", "inter-16.pf2"]
    dropin = target / "etc/default/grub.d/bombadil.cfg"

    def terminal_after(before: str) -> str:
        return subprocess.run(["sh", "-c", f'{before}; . {dropin}; echo "$GRUB_TERMINAL_OUTPUT"'],
                              capture_output=True, text=True, check=True).stdout.strip()
    assert terminal_after("GRUB_TERMINAL_OUTPUT=console") == "gfxterm"
    # A test install that asked for the serial line keeps it.
    assert terminal_after('GRUB_TERMINAL_OUTPUT="console serial"') == "console serial"
    # No theme: GRUB applies one only once its menu shows, which it does not unless Esc is tapped, and this one has no
    # menu components, so the menu held open with Esc would be empty.
    assert "GRUB_THEME" not in dropin.read_text()


def test_the_password_screen_is_set_before_any_entry_asks_for_the_password():
    script = PAYLOAD / "etc/grub.d/000_bombadil_screen"
    assert sorted(["00_header", "10_linux", script.name])[0] == script.name   # grub-mkconfig runs them in name order

    def block(terminal: str | None) -> str:
        env = {"PATH": "/usr/bin:/bin", **({} if terminal is None else {"GRUB_TERMINAL_OUTPUT": terminal})}
        return subprocess.run(["sh", str(script)], capture_output=True, text=True, check=True, env=env).stdout

    shown = block("gfxterm")
    assert "loadfont ($root)/grub/themes/bombadil/inter-16.pf2" in shown
    assert "background_image ($root)/grub/themes/bombadil/background.png" in shown
    # The font is loaded first and the whole block is conditional on it, so a missing font changes nothing.
    assert shown.index("loadfont") < shown.index("terminal_output gfxterm") < shown.index("background_image")
    assert "if loadfont" in shown and shown.rstrip().endswith("fi")
    # The serial line of a test install, and an install with no font (the drop-in is not written), stay text.
    for terminal in ("console serial", "console", None):
        assert block(terminal) == "", terminal


def test_the_font_the_installer_makes_is_the_one_the_screen_loads():
    install = INSTALL.read_text()
    screen = (PAYLOAD / "etc/grub.d/000_bombadil_screen").read_text()
    assert "grub-mkfont -s 16" in install and "/efi/grub/themes/bombadil/inter-16.pf2" in install
    assert "grub/themes/bombadil/inter-16.pf2" in screen
    assert (ROOT / "share/grub/bombadil/background.png").is_file()


def test_when_the_font_cannot_be_made_grub_keeps_its_plain_screen(tmp_path):
    target, chroot = theme_target(tmp_path, font_works=False)
    r = sh(f'{chroot}target="{target}"; grub_theme', env={"BOMBADIL_SHARE": str(ROOT / "share")})
    assert r.returncode == 0 and "GRUB keeps its plain screen" in r.stdout
    assert not (target / "efi/grub/themes/bombadil").exists()
    assert not (target / "etc/default/grub.d/bombadil.cfg").exists()


def test_an_image_without_the_theme_installs_without_one(tmp_path):
    target, chroot = theme_target(tmp_path)
    empty = tmp_path / "share"
    empty.mkdir()
    r = sh(f'{chroot}target="{target}"; grub_theme', env={"BOMBADIL_SHARE": str(empty)})
    assert r.returncode == 0 and not (target / "efi").exists()


# -- fstab, crypttab, initramfs -----------------------------------------------------------------------------

def test_fstab_names_disks_by_identifier_and_the_system_by_subvolume(tmp_path):
    shims = tmp_path / "shims"
    shim(shims, "blkid", 'case "${@: -1}" in /dev/mapper/root) echo FS-UUID;; /dev/vda1) echo ESP-UUID;; esac')
    target = tmp_path / "target"
    (target / "etc").mkdir(parents=True)
    sh(f'target="{target}"; root_dev=/dev/mapper/root; esp=/dev/vda1; write_fstab', path_first=shims)
    rows = [ln.split("\t") for ln in (target / "etc/fstab").read_text().splitlines() if not ln.startswith("#")]
    by_mount = {r[1]: r for r in rows}
    assert by_mount["/"][0] == "UUID=FS-UUID" and "subvol=@," in by_mount["/"][3] + ","
    assert by_mount["/home"][3].startswith("subvol=@home")
    assert by_mount["/.snapshots"][3] == "subvol=@snapshots"
    assert by_mount["/var/log"][3].startswith("subvol=@log")
    assert by_mount["/var/cache/pacman/pkg"][3] == "subvol=@pkg"
    assert by_mount["/efi"][0] == "UUID=ESP-UUID" and by_mount["/efi"][2] == "vfat"
    assert "/boot" not in by_mount  # the kernel is in the root itself


def test_an_unencrypted_install_has_no_crypttab_and_no_encrypt_hook(tmp_path):
    target = tmp_path / "target"
    (target / "etc/mkinitcpio.conf.d").mkdir(parents=True)
    (target / "etc/mkinitcpio.d").mkdir()
    (target / "etc/crypttab").write_text("stale\n")
    sh(f'target="{target}"; encrypt=no; write_initramfs_config')
    conf = (target / "etc/mkinitcpio.conf.d/bombadil.conf").read_text()
    assert "sd-encrypt" not in conf and "FILES=" not in conf and "base systemd autodetect" in conf
    assert not (target / "etc/crypttab").exists()


def test_an_encrypted_install_carries_the_key_file_and_opens_the_disk_in_the_initramfs(tmp_path):
    target = tmp_path / "target"
    (target / "etc/mkinitcpio.conf.d").mkdir(parents=True)
    (target / "etc/mkinitcpio.d").mkdir()
    key = tmp_path / "root.key"
    key.write_bytes(b"k" * 64)
    sh(f'target="{target}"; encrypt=yes; keyfile="{key}"; luks_uuid=1234-ABCD; write_initramfs_config')
    conf = (target / "etc/mkinitcpio.conf.d/bombadil.conf").read_text()
    assert "sd-encrypt" in conf and "FILES=(/etc/cryptsetup-keys.d/root.key)" in conf
    crypttab = (target / "etc/crypttab").read_text().split()
    assert crypttab[:3] == ["root", "UUID=1234-ABCD", "/etc/cryptsetup-keys.d/root.key"] and "x-initrd.attach" in crypttab[3]
    keyfile = target / "etc/cryptsetup-keys.d/root.key"
    assert keyfile.read_bytes() == b"k" * 64 and stat.S_IMODE(keyfile.stat().st_mode) == 0o400
    assert stat.S_IMODE((target / "etc/crypttab").stat().st_mode) == 0o600
    # Hooks in the order the boot needs: the encrypt hook after the drivers for the disk and before the filesystems.
    hooks = next(ln for ln in conf.splitlines() if ln.startswith("HOOKS="))
    assert hooks.index("block") < hooks.index("sd-encrypt") < hooks.index("filesystems")


def test_the_kernel_and_initramfs_are_made_in_the_roots_own_boot_folder(tmp_path):
    target = tmp_path / "target"
    (target / "etc/mkinitcpio.conf.d").mkdir(parents=True)
    (target / "etc/mkinitcpio.d").mkdir()
    sh(f'target="{target}"; encrypt=no; write_initramfs_config')
    preset = (target / "etc/mkinitcpio.d/linux.preset").read_text()
    for want in ('ALL_kver="/boot/vmlinuz-linux"', 'default_image="/boot/initramfs-linux.img"',
                 'fallback_image="/boot/initramfs-linux-fallback.img"'):
        assert want in preset


# -- what comes along -----------------------------------------------------------------------------------------

def carry_fixture(tmp_path):
    live = tmp_path / "live"
    target = tmp_path / "target"
    (live / ".claude").mkdir(parents=True)
    (live / ".claude/credentials.json").write_text("stick-login")
    (live / ".claude.json").write_text('{"stick": true}')
    (live / ".agents/skills/tidy").mkdir(parents=True)
    (live / ".agents/skills/tidy/SKILL.md").write_text("a skill made on the stick")
    (live / ".config/bombadil").mkdir(parents=True)
    (live / ".config/bombadil/config.toml").write_text('provider = "claude"\n')
    (live / ".local/state/bombadil").mkdir(parents=True)
    (live / ".local/state/bombadil/undo.json").write_text('{"snapshot": 12}')
    (live / "Documents").mkdir()
    (live / "Documents/notes.txt").write_text("not on the list")
    (live / "Apps/demo").mkdir(parents=True)
    (live / "Apps/demo/main.qml").write_text("made before")
    (live / "Notes").mkdir()
    (live / "Notes/2026-10-05.md").write_text("- 09:00 call the bank\n")
    (target / "home/user").mkdir(parents=True)
    return live, target


def run_carry(tmp_path, live, target, mode, carry=None):
    """carry() with P_CARRY from the plan module, as the installer has it: the shipped list, or the plan's own."""
    args = "--plan " + str(tmp_path / "plan.json")
    (tmp_path / "plan.json").write_text(json.dumps({"disk": "/dev/vda", **({"carry": carry} if carry is not None else {})}))
    sh(f'parse_args {args}; load_plan; target="{target}"; live_home="{live}"; mode={mode}; carry',
       env={"BOMBADIL_NM_CONNECTIONS": str(tmp_path / "none")})


def test_a_fresh_install_brings_what_the_carry_list_names_and_nothing_else(tmp_path):
    live, target = carry_fixture(tmp_path)
    run_carry(tmp_path, live, target, "fresh")
    home = target / "home/user"
    assert (home / ".claude/credentials.json").read_text() == "stick-login"
    assert (home / ".claude.json").read_text() == '{"stick": true}'
    assert (home / ".agents/skills/tidy/SKILL.md").read_text() == "a skill made on the stick"
    assert (home / ".config/bombadil/config.toml").exists()
    assert (home / "Apps/demo/main.qml").read_text() == "made before"   # on the shipped list
    assert (home / "Notes/2026-10-05.md").read_text() == "- 09:00 call the bank\n"
    assert not (home / "Documents").exists()                            # not on it
    # A restore-point number from another system means nothing on this one.
    assert not (home / ".local/state/bombadil/undo.json").exists()


def test_the_installed_system_keeps_the_desks_places_and_what_tips_has_taught(tmp_path):
    live, target = tmp_path / "live", tmp_path / "target"
    state = live / ".local/state/bombadil"
    state.mkdir(parents=True)
    (state / "tips.json").write_text('{"first_ready": "2026-11-09", "days": ["2026-11-09"]}')
    (state / "desk.toml").write_text('hidden = ["machine"]\n')
    (state / "turns.jsonl").write_text("a turn\n")            # the log of turns stays with the live session
    (live / ".config/bombadil").mkdir(parents=True)
    (live / ".config/bombadil/config.toml").write_text('provider = "claude"\n')
    (target / "home/user").mkdir(parents=True)
    run_carry(tmp_path, live, target, "fresh")
    home = target / "home/user"
    kept = {str(p.relative_to(home)): p.read_text() for p in home.rglob("*") if p.is_file()}
    assert kept == {
        ".local/state/bombadil/tips.json": '{"first_ready": "2026-11-09", "days": ["2026-11-09"]}',
        ".local/state/bombadil/desk.toml": 'hidden = ["machine"]\n',
        ".config/bombadil/config.toml": 'provider = "claude"\n'}


def test_promises_and_watchers_made_on_the_stick_come_along(tmp_path):
    live, target = tmp_path / "live", tmp_path / "target"
    units, kept = live / ".config/systemd/user", live / ".local/state/bombadil/standing/watch-new-pdfs"
    (units / "timers.target.wants").mkdir(parents=True)
    kept.mkdir(parents=True)
    (units / "bombadil-watch-new-pdfs.timer").write_text("[Timer]\n")
    (units / "timers.target.wants/bombadil-watch-new-pdfs.timer").symlink_to(
        "/home/user/.config/systemd/user/bombadil-watch-new-pdfs.timer")
    (kept / "check").write_text("#!/bin/bash\n")
    (kept / "check").chmod(0o700)
    (target / "home/user").mkdir(parents=True)
    run_carry(tmp_path, live, target, "fresh")
    home = target / "home/user"
    assert (home / ".config/systemd/user/bombadil-watch-new-pdfs.timer").is_file()
    # The link that has systemd start it at sign-in.
    assert (home / ".config/systemd/user/timers.target.wants/bombadil-watch-new-pdfs.timer").is_symlink()
    assert os.access(home / ".local/state/bombadil/standing/watch-new-pdfs/check", os.X_OK)


def test_a_live_system_with_nothing_to_carry_over_installs_all_the_same(tmp_path):
    live, target = tmp_path / "live", tmp_path / "target"
    live.mkdir()
    (target / "home/user").mkdir(parents=True)
    run_carry(tmp_path, live, target, "fresh")
    assert list((target / "home/user").rglob("*")) == []


def test_only_what_the_person_chose_to_bring_comes(tmp_path):
    live, target = carry_fixture(tmp_path)
    run_carry(tmp_path, live, target, "fresh", carry=[".config/bombadil"])
    home = target / "home/user"
    assert (home / ".config/bombadil/config.toml").exists()
    assert not (home / ".claude").exists() and not (home / "Apps").exists()


def test_a_refresh_never_replaces_a_sign_in_the_home_folder_already_has(tmp_path):
    live, target = carry_fixture(tmp_path)
    home = target / "home/user"
    (home / ".claude").mkdir()
    (home / ".claude/credentials.json").write_text("home-login")
    (home / ".claude.json").write_text('{"home": true}')
    (home / ".local/state/bombadil").mkdir(parents=True)
    (home / ".local/state/bombadil/undo.json").write_text('{"snapshot": 3}')
    run_carry(tmp_path, live, target, "refresh")
    assert (home / ".claude/credentials.json").read_text() == "home-login"
    assert (home / ".claude.json").read_text() == '{"home": true}'
    # What the home folder lacks still comes, so a refresh of a home that never signed in gets the stick's.
    assert (home / ".config/bombadil/config.toml").exists()
    # The number of a restore point from before the refresh is gone.
    assert not (home / ".local/state/bombadil/undo.json").exists()


def test_a_refresh_brings_the_sign_in_into_a_home_that_has_none(tmp_path):
    live, target = carry_fixture(tmp_path)
    run_carry(tmp_path, live, target, "refresh")
    assert (target / "home/user/.claude/credentials.json").read_text() == "stick-login"


def test_a_refresh_adds_the_sticks_notes_to_this_computers_and_replaces_none(tmp_path):
    live, target = carry_fixture(tmp_path)
    notes = target / "home/user/Notes"
    notes.mkdir(parents=True)
    (notes / "2026-10-05.md").write_text("- 10:00 written on this computer\n")
    (notes / "2026-10-04.md").write_text("same words\n")
    (live / "Notes/2026-10-04.md").write_text("same words\n")
    (live / "Notes/2026-10-06 Design review.md").write_text("new on the stick\n")
    run_carry(tmp_path, live, target, "refresh")
    assert {p.name: p.read_text() for p in notes.iterdir()} == {
        "2026-10-05.md": "- 10:00 written on this computer\n",
        "2026-10-05 (from the USB stick).md": "- 09:00 call the bank\n",
        "2026-10-04.md": "same words\n",
        "2026-10-06 Design review.md": "new on the stick\n"}
    run_carry(tmp_path, live, target, "refresh")     # a second refresh adds nothing twice
    assert len(list(notes.iterdir())) == 4


# -- a refresh keeps what is this computer's -------------------------------------------------------------------

def test_a_refresh_keeps_the_name_the_clock_the_networks_the_keys_and_the_lid_of_the_old_system(tmp_path):
    old = tmp_path / "top/@.before-refresh-20260930-120000"
    target = tmp_path / "target"
    for rel, text in {
        "etc/hostname": "morgans-laptop\n",
        "etc/machine-id": "0123456789abcdef0123456789abcdef\n",
        "etc/locale.conf": "LANG=pt_PT.UTF-8\n",
        "etc/NetworkManager/system-connections/home.nmconnection": "[wifi]\nssid=home\n",
        "etc/ssh/ssh_host_ed25519_key": "hostkey",
        "etc/ssh/ssh_host_ed25519_key.pub": "hostkey.pub",
        "etc/ssh/ssh_config": "not a host key",
        "etc/cryptsetup-keys.d/root.key": "k",
        "var/lib/bombadil/recovery-key": "a-b-c",
        "etc/systemd/logind.conf.d/70-bombadil-lid.conf": "[Login]\nHandleLidSwitch=ignore\n",
        "etc/systemd/logind.conf.d/80-other.conf": "not kept",
        "etc/shadow": "root:!:1::::::\nuser:$6$salt$hash:1::::::\n",
        "etc/passwd": "not kept",
    }.items():
        f = old / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    (old / "etc/localtime").symlink_to("/usr/share/zoneinfo/Europe/Lisbon")
    (target / "etc").mkdir(parents=True)
    shims = tmp_path / "shims"
    shim(shims, "pacman", 'printf "base\\nvim\\n"')
    sh(f'work="{tmp_path}"; target="{target}"; old="{old.name}"; image=/run/none; old_packages=""; refresh_keep; '
       f'echo "$old_hash" >"{tmp_path}/hash"', path_first=shims)
    assert (target / "etc/hostname").read_text() == "morgans-laptop\n"
    assert (target / "etc/machine-id").exists() and (target / "etc/locale.conf").exists()
    assert (target / "etc/NetworkManager/system-connections/home.nmconnection").exists()
    assert (target / "etc/ssh/ssh_host_ed25519_key").exists() and (target / "etc/ssh/ssh_host_ed25519_key.pub").exists()
    assert not (target / "etc/ssh/ssh_config").exists() and not (target / "etc/passwd").exists()
    assert (target / "etc/cryptsetup-keys.d/root.key").read_text() == "k"
    lid = target / "etc/systemd/logind.conf.d"
    assert [f.name for f in lid.iterdir()] == ["70-bombadil-lid.conf"]      # what was chosen for a closed lid
    assert (lid / "70-bombadil-lid.conf").read_text() == "[Login]\nHandleLidSwitch=ignore\n"
    assert (target / "etc/localtime").is_symlink() and os.readlink(target / "etc/localtime").endswith("Europe/Lisbon")
    assert (tmp_path / "hash").read_text().strip() == "$6$salt$hash"


def test_the_refresh_note_names_the_programs_the_old_system_had_that_the_new_one_does_not(tmp_path):
    shims = tmp_path / "shims"
    shim(shims, "pacman", 'printf "base\\nvim\\n"')
    target = tmp_path / "target"
    (target / "etc").mkdir(parents=True)
    old = tmp_path / "top/@.before-refresh-20260930-120000"
    old.mkdir(parents=True)
    sh(f'work="{tmp_path}"; target="{target}"; old="{old.name}"; image=/run/none; '
       'old_packages="$(printf "base\\nhtop\\nvim\\nzoxide\\n")"; refresh_keep', path_first=shims)
    note = target / "var/lib/bombadil/refresh-20260930-120000.txt"
    assert note.read_text().split() == ["htop", "zoxide"]


# -- the record -----------------------------------------------------------------------------------------------

def record(tmp_path, *, mode="fresh", zone="Europe/Lisbon", source="detected", recovery="", old="", work=None,
           drivers="", image=""):
    target = tmp_path / "target"
    (target / "etc").mkdir(parents=True, exist_ok=True)
    link = target / "etc/localtime"
    link.unlink(missing_ok=True)
    link.symlink_to(f"/usr/share/zoneinfo/{zone}")
    where = f'work="{work}"; ' if work else ""
    sh(f'{where}target="{target}"; image="{image}"; mode={mode}; version="Bombadil 0.1"; encrypt={"yes" if recovery else "no"}; '
       f'kind=usb; recovery="{recovery}"; old="{old}"; stick_brought=(); drivers_added=({drivers}); '
       f'P_TIMEZONE_SOURCE={source}; record')
    return json.loads((target / "var/lib/bombadil/install.json").read_text()), target


def test_the_record_says_what_was_installed_where_the_zone_came_from_and_what_is_kept(tmp_path):
    rec, target = record(tmp_path)
    assert rec["layout"] == 1 and rec["mode"] == "fresh" and rec["encrypted"] is False
    assert rec["timezone"] == "Europe/Lisbon" and rec["timezone_source"] == "detected"
    assert rec["target_kind"] == "usb" and rec["recovery_key_pending"] is False and rec["kept_aside"] == []
    assert not (target / "var/log/bombadil/recovery-key").exists()
    assert rec["drivers"] == []


def test_the_record_names_the_drivers_the_installer_added(tmp_path):
    rec, _ = record(tmp_path, drivers="nvidia")
    assert rec["drivers"] == ["nvidia"]
    rec, _ = record(tmp_path, drivers="nvidia broadcom")
    assert rec["drivers"] == ["nvidia", "broadcom"]


def test_the_first_mark_of_an_update_is_the_day_the_image_was_made(tmp_path):
    """Arch's notes since that day count at the first update, however late the install is."""
    image = tmp_path / "airootfs"
    _, target = record(tmp_path, image=image)
    mark = target / "var/lib/bombadil/updated.json"
    assert not mark.exists()                       # no package says when it came: the update looks at the log instead

    def installed(root, when):
        desc = root / "var/lib/pacman/local/filesystem-2026.08.01-1/desc"
        desc.parent.mkdir(parents=True, exist_ok=True)
        desc.write_text(f"%NAME%\nfilesystem\n\n%BUILDDATE%\n1785542400\n\n%INSTALLDATE%\n{when}\n\n%SIZE%\n1\n")
        return desc

    desc = installed(image, 1788220800)
    installed(target, 1790000000)                  # what the stick had updated went in with today's date
    record(tmp_path, drivers="nvidia", image=image)
    assert json.loads(mark.read_text()) == {"updated": 1788220800} and stat.S_IMODE(mark.stat().st_mode) == 0o644
    desc.write_text("%NAME%\nfilesystem\n\n%INSTALLDATE%\n")
    record(tmp_path, image=image)                  # a record that says nothing is no reason for an install to fail


def test_a_copy_of_a_running_system_keeps_that_systems_own_mark(tmp_path):
    mark = tmp_path / "target/var/lib/bombadil/updated.json"
    mark.parent.mkdir(parents=True)
    mark.write_text('{"updated": 1789000000, "news_done": ["0123456789abcdef"]}')
    desc = tmp_path / "target/var/lib/pacman/local/filesystem-2026.08.01-1/desc"
    desc.parent.mkdir(parents=True)
    desc.write_text("%NAME%\nfilesystem\n\n%INSTALLDATE%\n1700000000\n")
    record(tmp_path)
    assert json.loads(mark.read_text()) == {"updated": 1789000000, "news_done": ["0123456789abcdef"]}


OLD_ROOT = "@.before-refresh-20261001-120000"


def old_record(tmp_path, content: str) -> Path:
    """The record on the root a refresh put aside, where the installer finds it: $work/top/$old."""
    f = tmp_path / "work/top" / OLD_ROOT / "var/lib/bombadil/install.json"
    f.parent.mkdir(parents=True)
    f.write_text(content)
    return tmp_path / "work"


def test_a_fresh_install_writes_the_same_moment_as_its_date_and_its_first_install(tmp_path):
    rec, _ = record(tmp_path)
    assert rec["first_installed"] == rec["date"]


def test_a_refresh_keeps_the_first_install_of_the_home_and_dates_itself_anew(tmp_path):
    work = old_record(tmp_path, json.dumps({"date": "2026-10-05T10:00:00+0000", "first_installed": "2026-09-30T08:00:00+0000"}))
    rec, _ = record(tmp_path, mode="refresh", old=OLD_ROOT, work=work)
    assert rec["first_installed"] == "2026-09-30T08:00:00+0000"
    assert rec["date"] != rec["first_installed"] and rec["date"] > "2026-10-05"
    # Written again later in the same refresh (after the programs from the stick): the first install is still the old one.
    again, _ = record(tmp_path, mode="refresh", old=OLD_ROOT, work=work)
    assert again["first_installed"] == "2026-09-30T08:00:00+0000"


def test_a_refresh_from_a_record_made_before_first_installed_existed_takes_that_records_date(tmp_path):
    work = old_record(tmp_path, json.dumps({"date": "2026-10-05T10:00:00+0000", "layout": 1}))
    rec, _ = record(tmp_path, mode="refresh", old=OLD_ROOT, work=work)
    assert rec["first_installed"] == "2026-10-05T10:00:00+0000"


@pytest.mark.parametrize("content", [None, "not json", "[]", "{}"])
def test_a_refresh_with_no_usable_old_record_starts_the_count_from_now(tmp_path, content):
    work = old_record(tmp_path, content) if content is not None else tmp_path / "work"
    rec, _ = record(tmp_path, mode="refresh", old=OLD_ROOT, work=work)
    assert rec["first_installed"] == rec["date"]


def test_a_recovery_key_waits_for_its_first_showing_and_only_the_owner_can_read_it(tmp_path):
    rec, target = record(tmp_path, recovery="abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh")
    key = target / "var/log/bombadil/recovery-key"
    assert rec["recovery_key_pending"] is True and rec["encrypted"] is True
    assert stat.S_IMODE(key.stat().st_mode) == 0o600 and key.read_text().startswith("abcdefgh-")
    assert stat.S_IMODE(key.parent.stat().st_mode) == 0o700
    # /var/log is its own subvolume, so no restore point of the system keeps a copy.
    assert not (target / "var/lib/bombadil/recovery-key").exists()
    # The record itself never holds the key.
    assert "abcdefgh" not in (target / "var/lib/bombadil/install.json").read_text()


def test_a_key_that_was_not_shown_yet_moves_out_of_the_new_system_in_a_refresh(tmp_path):
    early = tmp_path / "target/var/lib/bombadil/recovery-key"
    early.parent.mkdir(parents=True)
    early.write_text("abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh\n")
    rec, target = record(tmp_path, mode="refresh")
    assert rec["recovery_key_pending"] is True and not early.exists()
    assert (target / "var/log/bombadil/recovery-key").read_text().startswith("abcdefgh-")


def test_the_recovery_key_is_shown_on_the_screen_and_never_goes_through_the_log(tmp_path):
    # Everything the installer says goes through tee into a log that is copied onto the new disk.
    log = tmp_path / "install.log"
    screen = tmp_path / "screen"
    key = "abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh-abcdefgh"
    sh(f'recovery="{key}"; exec 3>"{screen}"; {{ say before; show_recovery_key; say after; }} 2>&1 | tee -a "{log}" >/dev/null')
    assert key in screen.read_text() and "write it down" in screen.read_text().lower()
    assert key not in log.read_text() and "before" in log.read_text()


def test_when_there_is_no_screen_to_show_the_key_on_the_run_says_where_it_is_kept(tmp_path):
    r = sh('recovery=abc; show_recovery_key', check=False)
    assert r.returncode != 0 and "abc" not in r.stdout + r.stderr
    assert "recovery-key" in INSTALL.read_text().split("show_recovery_key ||", 1)[1].splitlines()[0]


def test_the_log_copied_onto_the_new_disk_is_private_to_its_owner(tmp_path):
    target = tmp_path / "t"
    (target / "var/log").mkdir(parents=True)
    log = tmp_path / "log"
    log.write_text("what happened\n")
    log.chmod(0o644)
    shims = tmp_path / "shims"
    shim(shims, "mountpoint", f'[[ "$2" == "{target}" ]]')
    shim(shims, "umount", "true")
    shim(shims, "sync", "true")
    sh(f'LOG="{log}"; work="{tmp_path}/w"; target="{target}"; phase=erased; mode=fresh; set +e; cleanup', path_first=shims, check=False)
    copy = target / "var/log/bombadil-install.log"
    assert copy.read_text() == "what happened\n" and stat.S_IMODE(copy.stat().st_mode) == 0o600


def test_a_refresh_keeps_the_zone_it_found_and_a_utc_only_system_has_not_been_told_one(tmp_path):
    rec, _ = record(tmp_path, mode="refresh", zone="America/Vancouver", source="unset", old="@.before-refresh-1")
    assert rec["timezone_source"] == "chosen" and rec["kept_aside"] == ["@.before-refresh-1", "@snapshots.@.before-refresh-1"]
    rec, _ = record(tmp_path, mode="refresh", zone="UTC", source="detected", old="@.before-refresh-1")
    assert rec["timezone_source"] == "unset"


# -- undo -----------------------------------------------------------------------------------------------------

def rollback_fixture(tmp_path, *, with_kernel=True):
    """A fake top level: what `mount -o subvolid=5` would show, put in place by a mount shim."""
    top = tmp_path / "fake-top"
    (top / "@/boot").mkdir(parents=True)
    (top / "@/boot/vmlinuz-linux").write_text("new kernel")
    (top / "@/marker").write_text("current")
    snap = top / "@snapshots/12/snapshot"
    (snap / "boot").mkdir(parents=True)
    if with_kernel:
        (snap / "boot/vmlinuz-linux").write_text("kernel of 12")
    (snap / "marker").write_text("snapshot 12")
    shims = tmp_path / "shims"
    shim(shims, "btrfs", '[[ "$1 $2" == "subvolume snapshot" ]] || exit 1\ncp -a "$3" "$4"')
    shim(shims, "findmnt", "echo /dev/mapper/root")
    return top, shims


def test_a_second_way_back_keeps_the_root_the_first_one_put_in_out_of_undones_reach(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, after = run_rollback(tmp_path, top, shims, "--way-back", "12")
    assert r.returncode == 0, r.stderr
    # What the person had is kept as usual, and the root put in says it has not reached the desktop yet.
    assert [(p / "marker").read_text() for p in after.glob("@.undone-*")] == ["current"]
    assert (after / "@/var/lib/bombadil/recovery/untried").is_file()

    again = tmp_path / "again"
    again.mkdir()
    top, shims = rollback_fixture(again)
    (top / "@/var/lib/bombadil/recovery").mkdir(parents=True)
    (top / "@/var/lib/bombadil/recovery/untried").write_text("")   # it did not start either
    r, after = run_rollback(again, top, shims, "--way-back", "12")
    assert r.returncode == 0, r.stderr
    assert not list(after.glob("@.undone-*")) and len(list(after.glob("@.tried-*"))) == 1


def test_a_plain_undo_marks_nothing(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert not (after / "@/var/lib/bombadil/recovery/untried").exists()


def carries_a_way_back(root):
    """The files a restore point, or a root kept aside, can bring with it from an earlier way back."""
    there = root / "var/lib/bombadil/recovery"
    there.mkdir(parents=True, exist_ok=True)
    (there / "note.json").write_text('{"id": "an-older-boot"}')
    (there / "untried").write_text("")


@pytest.mark.parametrize("args", [("12",), ("--way-back", "12"), ("undone",), ("refresh",)])
def test_each_root_put_in_writes_the_boot_menu_again_and_says_no_older_way_back(tmp_path, args):
    top, shims = rollback_fixture(tmp_path)
    if args == ("undone",):
        carries_a_way_back(kept_root(top, "20261001-100000", "kept"))
    elif args == ("refresh",):
        carries_a_way_back(old_system(top, "20261001-100000", "old"))
    else:
        carries_a_way_back(top / "@snapshots/12/snapshot")
    r, after = run_rollback(tmp_path, top, shims, *args)
    assert r.returncode == 0, r.stderr
    there = after / "@/var/lib/bombadil/recovery"
    assert (there / "menu-due").is_file() and not (there / "note.json").read_text()
    assert (there / "untried").exists() == (args[0] == "--way-back")


def test_cancelling_an_undo_before_the_restart_keeps_the_line_of_the_latest_way_back(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    kept = kept_root(top, "20261001-100000", "the root before the undo")
    for root in (kept, top / "@"):
        (root / "var/lib/bombadil/recovery").mkdir(parents=True)
        (root / "var/lib/bombadil/recovery/note.json").write_text('{"id": "the-latest-boot"}')
    r, after = run_rollback(tmp_path, top, shims, "undone")
    assert r.returncode == 0, r.stderr
    assert (after / "@/var/lib/bombadil/recovery/note.json").read_text() == '{"id": "the-latest-boot"}'


def test_an_undo_by_number_keeps_the_line_of_the_latest_way_back(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    carries_a_way_back(top / "@snapshots/12/snapshot")
    (top / "@/var/lib/bombadil/recovery").mkdir(parents=True)
    (top / "@/var/lib/bombadil/recovery/note.json").write_text('{"id": "the-latest-boot"}')
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert (after / "@/var/lib/bombadil/recovery/note.json").read_text() == '{"id": "the-latest-boot"}'


def old_system(top, stamp, marker, *, complete=True, incomplete=False):
    """A system a refresh put aside."""
    d = top / f"@.before-refresh-{stamp}"
    (d / "boot").mkdir(parents=True)
    (d / "boot/vmlinuz-linux").write_text("old kernel")
    (d / "usr/lib/modules").mkdir(parents=True)
    (d / "marker").write_text(marker)
    if complete:
        (d / "etc").mkdir()
        (d / "etc/fstab").write_text("# fstab\n")
    if incomplete:
        (d / "var/lib/bombadil").mkdir(parents=True)
        (d / "var/lib/bombadil/install-incomplete").write_text("")
    return d


def run_rollback(tmp_path, top, shims, *args):
    (tmp_path / "tmp").mkdir(exist_ok=True)
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    # The mount shim copies into the script's temporary folder; umount copies back out, which is what
    # lets the test read the renames the script made at the top level.
    shim(shims, "mount", f'cp -a "{top}/." "${{@: -1}}/"')
    shim(shims, "umount", f'rm -rf "{work}/after"; mkdir -p "{work}/after"; cp -a "$1/." "{work}/after/"; find "$1" -mindepth 1 -delete')
    r = subprocess.run([str(ROLLBACK), "--device", "/dev/null", *args], capture_output=True, text=True,
                       env={"PATH": f"{shims}:/usr/bin:/bin", "TMPDIR": str(tmp_path / "tmp")})
    return r, work / "after"


def test_undo_puts_the_restore_point_in_as_the_system_and_keeps_the_old_one(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "snapshot 12"
    undone = [p for p in after.iterdir() if p.name.startswith("@.undone-")]
    assert len(undone) == 1 and (undone[0] / "marker").read_text() == "current"


def test_undo_refuses_a_restore_point_with_no_kernel_to_start_and_changes_nothing(tmp_path):
    top, shims = rollback_fixture(tmp_path, with_kernel=False)
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 1 and "no kernel of its own" in r.stderr
    assert (after / "@/marker").read_text() == "current" and not any(p.name.startswith("@.undone-") for p in after.iterdir())


def test_a_system_from_before_the_kernel_moved_into_the_root_still_undoes(tmp_path):
    # Its kernel is on the EFI partition, so no restore point has one and none needs one.
    top, shims = rollback_fixture(tmp_path, with_kernel=False)
    (top / "@/boot/vmlinuz-linux").unlink()
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "snapshot 12"


def test_undo_of_a_restore_point_that_does_not_exist_is_refused(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, _ = run_rollback(tmp_path, top, shims, "99")
    assert r.returncode == 1 and "no snapshot 99" in r.stderr


def test_undoing_a_refresh_puts_the_old_system_and_its_restore_points_back(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    old_system(top, "20260930-120000", "before the refresh")
    (top / "@snapshots.@.before-refresh-20260930-120000/7").mkdir(parents=True)
    r, after = run_rollback(tmp_path, top, shims, "refresh")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "before the refresh"
    assert (after / "@snapshots/7").is_dir()
    assert any(p.name.startswith("@.after-refresh-") and (p / "marker").read_text() == "current" for p in after.iterdir())


def test_undoing_a_refresh_with_nothing_to_go_back_to_is_refused(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, _ = run_rollback(tmp_path, top, shims, "refresh")
    assert r.returncode == 1 and "no system from before a refresh" in r.stderr


def test_undoing_a_refresh_goes_back_to_the_whole_system_not_to_a_half_made_one(tmp_path):
    # A refresh that stopped part way leaves its own half system newer than the user's; it must never be chosen.
    top, shims = rollback_fixture(tmp_path)
    old_system(top, "20260930-100000", "the user's own system")
    old_system(top, "20260930-110000", "half of a refresh", incomplete=True)
    old_system(top, "20260930-120000", "a bare folder", complete=False)
    r, after = run_rollback(tmp_path, top, shims, "refresh")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "the user's own system"


def test_undo_finishes_when_an_earlier_one_stopped_with_no_system_in_place(tmp_path):
    # Two renames with a stop between them leave no @; running undo again puts one in.
    top, shims = rollback_fixture(tmp_path)
    shutil.move(top / "@", top / "@.undone-earlier")
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "snapshot 12" and (after / "@.undone-earlier/marker").exists()


def test_undo_takes_the_snapshot_before_it_moves_the_system_so_a_failure_leaves_the_system_alone(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    shim(shims, "btrfs", "exit 1")
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode != 0
    assert (after / "@/marker").read_text() == "current"


def test_redo_before_the_restart_puts_the_running_root_back(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    (top / "@/marker").write_text("snapshot 12")           # the undo put this in ...
    for stamp, marker in (("20260101-000000", "older"), ("20261224-120000", "was running")):
        (top / f"@.undone-{stamp}/boot").mkdir(parents=True)
        (top / f"@.undone-{stamp}/boot/vmlinuz-linux").write_text("kernel")
        (top / f"@.undone-{stamp}/marker").write_text(marker)
    r, after = run_rollback(tmp_path, top, shims, "undone")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "was running"      # the newest one kept
    kept = sorted(p for p in after.iterdir() if p.name.startswith("@.undone-"))
    assert [(p / "marker").read_text() for p in kept] == ["older", "snapshot 12"]


def test_redo_can_name_the_root_it_puts_back(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    for stamp, marker in (("20261224-120000", "was running"), ("20261225-010000", "another undo's")):
        (top / f"@.undone-{stamp}/boot").mkdir(parents=True)
        (top / f"@.undone-{stamp}/boot/vmlinuz-linux").write_text("kernel")
        (top / f"@.undone-{stamp}/marker").write_text(marker)
    r, after = run_rollback(tmp_path, top, shims, "undone", "@.undone-20261224-120000")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "was running"
    r, after = run_rollback(tmp_path, top, shims, "undone", "@.undone-nothing")
    assert r.returncode == 1 and "no root kept" in r.stderr


def test_undo_says_where_it_kept_the_root_it_replaced_and_never_over_an_earlier_one(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    kept = [p.name for p in after.iterdir() if p.name.startswith("@.undone-")]
    assert f"the previous root is kept as {kept[0]}" in r.stdout


def test_redo_with_nothing_undone_changes_nothing(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, after = run_rollback(tmp_path, top, shims, "undone")
    assert r.returncode == 1 and "nothing was undone" in r.stderr
    assert (after / "@/marker").read_text() == "current"


def test_undo_works_where_the_system_cannot_exchange_two_names_in_one_step(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    real_mv = shutil.which("mv")
    shim(shims, "mv", f'[[ "$1" == --exchange ]] && exit 1\nexec {real_mv} "$@"')
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "snapshot 12"
    assert any((p / "marker").read_text() == "current" for p in after.iterdir() if p.name.startswith("@.undone-"))


# -- btrfs, as a folder with a list of which folders are subvolumes ---------------------------------------------

def btrfs_shim(shims: Path, state: Path | None = None) -> None:
    """A subvolume is a folder with a marker file in it, so it stays one when it is renamed."""
    shim(shims, "btrfs", """mark=.subvolume
case "$1 $2" in
  "subvolume create") mkdir "$3" && touch "$3/$mark" ;;
  "subvolume show") [[ -e "$3/$mark" ]] ;;
  "subvolume delete") rm -rf "${@: -1}" ;;
  "subvolume snapshot") cp -a "$3" "$4" && touch "$4/$mark" ;;
  "subvolume get-default") echo "ID 5 (FS_TREE)" ;;
  *) exit 1 ;;
esac""")


def make_top(tmp_path, *, layout1: bool):
    work = tmp_path / "work"
    top = work / "top"
    state = None
    shims = tmp_path / "shims"
    btrfs_shim(shims)
    names = ["@", "@home", "@snapshots"] + (["@log", "@pkg"] if layout1 else [])
    for n in names:
        (top / n).mkdir(parents=True)
        (top / n / ".subvolume").touch()
    (top / "@/boot").mkdir()
    (top / "@/boot/vmlinuz-linux").write_text("kernel")
    (top / "@/etc").mkdir()
    (top / "@/etc/fstab").write_text("UUID=x\t/boot\tvfat\tumask=0077\t0 2\n")
    (top / "@/marker").write_text("the user's system")
    (top / "@snapshots/3").mkdir()
    (top / "@home/user").mkdir()
    if layout1:
        (top / "@log/journal-marker").write_text("logs")
    shim(shims, "pacman", "printf 'base\\nvim\\n'")
    shim(shims, "mount", "true")
    shim(shims, "umount", "true")
    return work, top, shims, state


def result(r):
    """The fields the last line of a run printed."""
    return r.stdout.strip().splitlines()[-1].split("|")


def refresh_aside(tmp_path, *, layout1: bool):
    work, top, shims, state = make_top(tmp_path, layout1=layout1)
    r = sh(f'work="{work}"; esp=/dev/null; old=""; resume=0; refresh_aside; echo "$old|$made_log|$made_pkg|$phase"',
           path_first=shims, check=False)
    return r, work, top, state


def test_refresh_of_a_disk_that_is_already_layout_1_keeps_its_logs_and_package_cache(tmp_path):
    # Every layout-1 disk has @log and @pkg; making them again failed, after the system was already moved aside.
    r, work, top, state = refresh_aside(tmp_path, layout1=True)
    assert r.returncode == 0, r.stderr
    old, made_log, made_pkg, phase = result(r)
    assert old.startswith("@.before-refresh-") and (made_log, made_pkg, phase) == ("0", "0", "aside")
    assert (top / "@log/journal-marker").read_text() == "logs"
    assert (top / old / "marker").read_text() == "the user's system"
    assert (top / "@").is_dir() and not (top / "@/marker").exists()
    assert (top / f"@snapshots.{old}/3").is_dir()


def test_the_new_system_is_marked_unfinished_before_anything_is_copied_into_it(tmp_path):
    # A stop nothing can catch (power lost, the machine killed) during the copy then leaves a marked system:
    # the next refresh starts over from the old one, and undo does not take the half-made one for a whole one.
    r, work, top, state = refresh_aside(tmp_path, layout1=True)
    assert r.returncode == 0, r.stderr
    assert (top / "@/var/lib/bombadil/install-incomplete").exists()
    # ...and the old system, which has none, is still the one to go back to.
    assert not (top / result(r)[0] / "var/lib/bombadil/install-incomplete").exists()


def test_refresh_of_an_older_disk_makes_the_logs_and_package_subvolumes_and_notes_it(tmp_path):
    r, work, top, state = refresh_aside(tmp_path, layout1=False)
    assert r.returncode == 0, r.stderr
    assert result(r)[1:3] == ["1", "1"]
    assert (top / "@log").is_dir() and (top / "@pkg").is_dir()


def test_the_old_fstab_is_pointed_at_the_new_boot_partition_and_its_old_text_is_kept_to_go_back(tmp_path):
    r, work, top, state = refresh_aside(tmp_path, layout1=False)
    old = result(r)[0]
    assert "\t/efi\tvfat" in (top / old / "etc/fstab").read_text()
    assert "\t/boot\tvfat" in (top / old / "etc/fstab.bombadil-backup").read_text()


def test_a_refresh_that_stops_before_the_boot_files_change_puts_the_old_system_straight_back(tmp_path):
    r, work, top, state = refresh_aside(tmp_path, layout1=False)
    old = result(r)[0]
    (top / "@/half-copied").write_text("x")
    shims = tmp_path / "shims"
    r = sh(f'work="{work}"; old="{old}"; made_log=1; made_pkg=1; refresh_restore; echo rc=$?', path_first=shims, check=False)
    assert "rc=0" in r.stdout, r.stderr
    assert (top / "@/marker").read_text() == "the user's system" and not (top / "@/half-copied").exists()
    assert (top / "@snapshots/3").is_dir() and not (top / "@log").exists() and not (top / "@pkg").exists()
    # The old fstab is as it was, so the old system starts as it always did.
    assert "\t/boot\tvfat" in (top / "@/etc/fstab").read_text() and not (top / "@/etc/fstab.bombadil-backup").exists()


@pytest.mark.parametrize("phase,mode,say", [
    ("checking", "fresh", "before anything on the disk was changed"),
    ("erased", "fresh", "after the disk was erased"),
    ("boot", "refresh", "Run the refresh again"),
])
def test_what_the_installer_says_when_it_stops_is_what_happened(tmp_path, phase, mode, say):
    shims = tmp_path / "shims"
    shim(shims, "mountpoint", "exit 1")
    r = sh(f'work="{tmp_path}/w"; target="{tmp_path}/t"; phase={phase}; mode={mode}; old=@.before-refresh-1; '
           'set +e; (exit 1); cleanup', path_first=shims, check=False)
    assert r.returncode == 1 and say in r.stdout


def test_a_refresh_that_put_everything_back_says_so(tmp_path):
    r, work, top, state = refresh_aside(tmp_path, layout1=False)
    old = result(r)[0]
    shims = tmp_path / "shims"
    shim(shims, "mountpoint", '[[ "$2" == "' + str(work / "top") + '" ]]')
    r = sh(f'work="{work}"; target="{tmp_path}/t"; phase=aside; mode=refresh; old="{old}"; made_log=1; made_pkg=1; '
           'set +e; (exit 1); cleanup', path_first=shims, check=False)
    assert "put everything back" in r.stdout and (top / "@/marker").exists()


# -- the subvolumes inside the home folder --------------------------------------------------------------------

def home_fixture(tmp_path):
    shims = tmp_path / "shims"
    btrfs_shim(shims)
    target = tmp_path / "target"
    (target / "home/user").mkdir(parents=True)
    return shims, None, target


def make_sub(shims, target, rel, check=True):
    return sh(f'target="{target}"; make_subvolume "{target}/home/user/{rel}"', path_first=shims, check=check)


def test_a_folder_with_files_becomes_a_subvolume_with_the_same_files_and_no_leftover(tmp_path):
    shims, state, target = home_fixture(tmp_path)
    d = target / "home/user/Projects"
    (d / "demo").mkdir(parents=True)
    (d / "demo/main.py").write_text("code")
    d.chmod(0o750)
    make_sub(shims, target, "Projects")
    assert (d / "demo/main.py").read_text() == "code" and (d / ".subvolume").exists()
    assert stat.S_IMODE(d.stat().st_mode) == 0o750
    assert not (target / "home/user/Projects.bombadil-old").exists() and not (target / "home/user/Projects.bombadil-new").exists()
    # Run again: nothing changes.
    make_sub(shims, target, "Projects")
    assert (d / "demo/main.py").read_text() == "code"


def test_a_folder_the_install_did_not_finish_converting_is_not_lost_or_orphaned(tmp_path):
    shims, state, target = home_fixture(tmp_path)
    home = target / "home/user"
    # Stopped between the two renames: the files are in the .bombadil-old folder and the folder is missing.
    (home / ".claude.bombadil-old").mkdir()
    (home / ".claude.bombadil-old/credentials.json").write_text("login")
    make_sub(shims, target, ".claude")
    assert (home / ".claude/credentials.json").read_text() == "login"
    assert not (home / ".claude.bombadil-old").exists()


def test_an_old_copy_beside_a_folder_that_has_files_stops_the_install_instead_of_hiding_either(tmp_path):
    shims, state, target = home_fixture(tmp_path)
    home = target / "home/user"
    (home / "Projects").mkdir()
    (home / "Projects/a.txt").write_text("a")
    (home / "Projects.bombadil-old").mkdir()
    (home / "Projects.bombadil-old/b.txt").write_text("b")
    r = make_sub(shims, target, "Projects", check=False)
    assert r.returncode != 0 and "left from an earlier try" in r.stderr
    assert (home / "Projects/a.txt").exists() and (home / "Projects.bombadil-old/b.txt").exists()


def test_a_new_folder_is_made_as_a_subvolume_owned_by_the_account_and_private_where_it_holds_a_sign_in(tmp_path):
    shims, state, target = home_fixture(tmp_path)
    make_sub(shims, target, ".claude")
    make_sub(shims, target, ".local/share/bombadil/browser")
    make_sub(shims, target, ".cache")
    home = target / "home/user"
    assert stat.S_IMODE((home / ".claude").stat().st_mode) == 0o700
    assert stat.S_IMODE((home / ".local/share/bombadil/browser").stat().st_mode) == 0o700
    assert stat.S_IMODE((home / ".cache").stat().st_mode) == 0o755
    assert (home / ".claude").stat().st_uid == (home).stat().st_uid


def test_a_link_is_left_alone(tmp_path):
    shims, state, target = home_fixture(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (target / "home/user/Projects").symlink_to(elsewhere)
    make_sub(shims, target, "Projects")
    assert (target / "home/user/Projects").is_symlink()


# -- the account -------------------------------------------------------------------------------------------------

def configure_run(tmp_path, *, mode, password="", old_hash=""):
    target = tmp_path / "target"
    (target / "etc/mkinitcpio.conf.d").mkdir(parents=True)
    (target / "etc/mkinitcpio.d").mkdir()
    log = tmp_path / "chroot.log"
    shims = tmp_path / "shims"
    shim(shims, "blkid", 'echo UUID-X')
    shim(shims, "arch-chroot", f'echo "CHROOT $*" >>"{log}"\ncat >>"{log}"')
    pw = password.replace("'", "'\\''")
    sh(f"""target="{target}"; mode={mode}; encrypt=no; root_dev=/dev/x; esp=/dev/y; P_HOSTNAME=""; P_TIMEZONE=UTC; P_KEYMAP=""
        password='{pw}'; old_hash='{old_hash}'; configure""", path_first=shims)
    return log.read_text()


def test_the_password_goes_to_the_account_on_standard_input_and_never_on_a_command_line(tmp_path):
    log = configure_run(tmp_path, mode="fresh", password="it's a $ecret: with spaces")
    assert "user:it's a $ecret: with spaces" in log
    chroot_lines = [ln for ln in log.splitlines() if ln.startswith("CHROOT")]
    assert not any("ecret" in ln for ln in chroot_lines)
    assert any(ln.endswith("chpasswd") for ln in chroot_lines)


def test_a_refresh_keeps_the_account_its_old_password_even_when_a_password_was_given_to_open_the_disk(tmp_path):
    log = configure_run(tmp_path, mode="refresh", password="the disk password", old_hash="$6$salt$hash")
    assert "user:$6$salt$hash" in log and "chpasswd -e" in log and "the disk password" not in log


@pytest.mark.parametrize("mode", ["fresh", "refresh"])
def test_lingering_is_the_packages_tmpfiles_line_and_the_installer_does_not_touch_it(tmp_path, mode):
    # Coding sessions outlive the session that started them because the user's systemd lingers. The bombadil
    # package's tmpfiles.d line makes the file; a refresh also keeps the old system's.
    log = configure_run(tmp_path, mode=mode, password="x", old_hash="$6$salt$hash")
    assert "/var/lib/systemd/linger" not in log
    tmpfiles = (PAYLOAD / "usr/lib/tmpfiles.d/bombadil.conf").read_text().splitlines()
    assert "f /var/lib/systemd/linger/user - - - -" in tmpfiles
    assert "var/lib/systemd/linger" in sh('printf "%s\\n" "${REFRESH_KEEP[@]}"').stdout.split()


def test_no_password_leaves_the_account_without_one(tmp_path):
    log = configure_run(tmp_path, mode="fresh", password="")
    assert "passwd -d user" in log


# -- what is refused before anything is touched -------------------------------------------------------------------

def probe_fixture(tmp_path, *, efi=True, size=40 << 30, types="", mounts="", stick="", tools=None):
    shims = tmp_path / "shims"
    for t in (tools if tools is not None else ["sgdisk", "wipefs", "mkfs.fat", "mkfs.btrfs", "btrfs", "blkid", "partprobe",
                                               "arch-chroot", "snapper", "grub-install", "cryptsetup", "systemd-cryptenroll"]):
        shim(shims, t, "true")
    shim(shims, "blockdev", f"echo {size}")
    shim(shims, "lsblk", f"""case "$*" in
  *FSTYPE*) printf '%s\\n' {types or "''"} ;; *TYPE*) echo disk ;; *MOUNTPOINTS*) echo '{mounts}' ;; *TRAN*) echo sata ;; *) echo ;;
esac""")
    shim(shims, "mountpoint", "exit 1")
    efi_dir = tmp_path / "efi"
    if efi:
        efi_dir.mkdir(exist_ok=True)
    return shims, {"BOMBADIL_EFI_SYSFS": str(efi_dir), "BOMBADIL_MODULES": str(tmp_path / "modules")}, stick


def run_probe(tmp_path, **kw):
    shims, env, stick = probe_fixture(tmp_path, **kw)
    (tmp_path / "modules/6.1.0").mkdir(parents=True, exist_ok=True)
    (tmp_path / "modules/6.1.0/vmlinuz").write_text("k")
    body = f'is_block() {{ true; }}; stick_disk() {{ echo "{stick}"; }}; disk=/dev/vda; mode=fresh; encrypt=no; P_KIND=""; probe; echo "kernel=$kernel"'
    return sh(body, env=env, path_first=shims, check=False)


def test_a_disk_that_passes_every_check_is_let_through(tmp_path):
    r = run_probe(tmp_path)
    assert r.returncode == 0, r.stderr
    assert "kernel=" in r.stdout and r.stdout.strip().endswith("vmlinuz")


@pytest.mark.parametrize("kw,message", [
    ({"efi": False}, "did not start in UEFI mode"),
    ({"stick": "/dev/vda"}, "is the USB stick Bombadil started from"),
    ({"size": 8 << 30}, "smaller than 16 GB"),
    ({"types": "iso9660"}, "holds a Bombadil install image"),
    ({"mounts": "/mnt/data"}, "is in use"),
    ({"tools": ["sgdisk"]}, "is missing from this system"),
])
def test_a_disk_that_should_not_be_written_is_refused_with_the_reason(tmp_path, kw, message):
    r = run_probe(tmp_path, **kw)
    assert r.returncode != 0 and message in r.stderr


def test_the_stick_is_refused_for_what_it_is_not_for_its_size(tmp_path):
    # An 8 GB stick is also too small; the message that matters is the one about the stick.
    r = run_probe(tmp_path, stick="/dev/vda", size=8 << 30)
    assert "USB stick Bombadil started from" in r.stderr


def test_a_key_file_and_a_recovery_key_are_needed_only_when_the_disk_is_encrypted(tmp_path):
    shims, env, _ = probe_fixture(tmp_path, tools=["sgdisk", "wipefs", "mkfs.fat", "mkfs.btrfs", "btrfs", "blkid", "partprobe",
                                                   "arch-chroot", "snapper", "grub-install"])
    (tmp_path / "modules/6.1.0").mkdir(parents=True, exist_ok=True)
    (tmp_path / "modules/6.1.0/vmlinuz").write_text("k")
    body = 'is_block() { true; }; stick_disk() { :; }; disk=/dev/vda; mode=fresh; P_KIND=""; encrypt=%s; probe'
    assert sh(body % "no", env=env, path_first=shims, check=False).returncode == 0
    r = sh(body % "yes", env=env, path_first=shims, check=False)
    assert r.returncode != 0 and "cryptsetup is missing" in r.stderr


def test_a_password_longer_than_grub_can_take_is_refused():
    r = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(printf "%0300d\\n" 7)', check=False)
    assert r.returncode != 0 and "longer than 254" in r.stderr


def test_the_longest_password_grub_can_take_is_let_through_and_one_more_is_not():
    # GRUB keeps two bytes of its 256-byte buffer back.
    ok = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(printf "%0254d\\n" 7); echo "${#password}"')
    assert ok.stdout.strip() == "254"
    r = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(printf "%0255d\\n" 7)', check=False)
    assert r.returncode != 0 and "longer than 254" in r.stderr


@pytest.mark.parametrize("password", ["pässwörd", "tab\there", "日本語", "emoji\U0001F600"])
def test_a_password_the_boot_screen_cannot_type_is_refused_before_the_disk_is_locked_with_it(password):
    # A password given on a descriptor never met the guided prompt's check, and an accented letter could be
    # stored on the disk and then never typed at GRUB: the person would be locked out of their own computer.
    r = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(printf "%s\\n" "$PW")', check=False,
           env={"PW": password})
    assert r.returncode != 0 and "cannot type" in r.stderr and password not in r.stderr


def test_spaces_and_symbols_a_us_keyboard_can_type_are_kept_exactly():
    r = sh('parse_args /dev/vda --password-fd 7; load_plan; read_password 7< <(printf "%s\\n" " a b!#~ "); echo "[$password]"')
    assert r.stdout.strip() == "[ a b!#~ ]"


def test_the_preset_does_not_name_a_config_so_the_drop_in_with_the_hooks_is_read(tmp_path):
    target = tmp_path / "target"
    (target / "etc/mkinitcpio.conf.d").mkdir(parents=True)
    (target / "etc/mkinitcpio.d").mkdir()
    sh(f'target="{target}"; encrypt=no; write_initramfs_config')
    preset = (target / "etc/mkinitcpio.d/linux.preset").read_text()
    # mkinitcpio -c (which a preset's ALL_config makes it do) skips /etc/mkinitcpio.conf.d.
    assert not [ln for ln in preset.splitlines() if ln.startswith("ALL_config")]
    assert "PRESETS=('default' 'fallback')" in preset


# -- programs installed on the stick ---------------------------------------------------------------------------------

def test_programs_installed_on_the_stick_come_along_from_the_stick_own_package_files(tmp_path):
    target = tmp_path / "target"
    (target / "var/cache/pacman/pkg").mkdir(parents=True)
    cache = tmp_path / "cache"
    cache.mkdir()
    for f in ("spotify-2-1-x86_64.pkg.tar.zst", "spotify-2-1-x86_64.pkg.tar.zst.sig", "libfoo-3-2-x86_64.pkg.tar.zst"):
        (cache / f).write_text("pkg")
    log = tmp_path / "log"
    shims = tmp_path / "shims"
    shim(shims, "pacman", """if [[ "$1" == --dbpath ]]; then printf 'base 1-1\\nvim 9-1\\nlibfoo 3-1\\n'
else printf 'base 1-1\\nvim 9-1\\nspotify 2-1\\nlibfoo 3-2\\nmissing 1-1\\n'; fi""")
    shim(shims, "arch-chroot", f'echo "CHROOT $*" >>"{log}"')
    r = sh(f'target="{target}"; image=/run/img; record() {{ echo RECORD >>"{log}"; }}; snapshot() {{ echo "SNAP $1" >>"{log}"; }}; '
           'replay_stick_packages; echo "brought=${stick_brought[*]}"',
           env={"BOMBADIL_STICK_CACHE": str(cache)}, path_first=shims)
    assert "brought=libfoo spotify" in r.stdout
    assert "missing 1-1 came from the stick but its package file is gone" in r.stderr + r.stdout
    text = log.read_text()
    assert "pacman -U --noconfirm --needed /var/cache/pacman/pkg/libfoo-3-2-x86_64.pkg.tar.zst /var/cache/pacman/pkg/spotify-2-1-x86_64.pkg.tar.zst" in text
    assert "SNAP Brought from the USB stick: libfoo, spotify" in text
    assert (target / "var/cache/pacman/pkg/spotify-2-1-x86_64.pkg.tar.zst.sig").exists()


def replay_fixture(tmp_path, stick: str, image: str, cache_files, drivers: str = ""):
    target = tmp_path / "target"
    (target / "var/cache/pacman/pkg").mkdir(parents=True)
    cache = tmp_path / "cache"
    cache.mkdir()
    for f in cache_files:
        (cache / f).write_text("pkg")
    log = tmp_path / "log"
    shims = tmp_path / "shims"
    shim(shims, "pacman", f"""if [[ "$1" == --dbpath ]]; then printf '{image}'; else printf '{stick}'; fi""")
    shim(shims, "arch-chroot", f'echo "CHROOT $*" >>"{log}"')
    r = sh(f'target="{target}"; image=/run/img; record() {{ echo RECORD >>"{log}"; }}; snapshot() {{ echo "SNAP $1" >>"{log}"; }}; '
           f'drivers_added=({drivers}); replay_stick_packages; echo "brought=${{stick_brought[*]:-}}"',
           env={"BOMBADIL_STICK_CACHE": str(cache)}, path_first=shims)
    return r, (log.read_text() if log.exists() else "")


@pytest.mark.parametrize("driver", ["nvidia", "broadcom", ""])
def test_a_newer_linux_from_the_stick_does_not_replace_the_one_a_driver_was_made_for(tmp_path, driver):
    # "Update everything" on the stick, then install: nvidia's module fits one kernel only, and nouveau is off.
    r, log = replay_fixture(
        tmp_path, stick="base 1-1\\nlinux 7.3.11.arch1-1\\nlinux-headers 7.3.11.arch1-1\\nspotify 2-1\\n",
        image="base 1-1\\nlinux 7.3.10.arch1-1\\n", drivers=driver,
        cache_files=["linux-7.3.11.arch1-1-x86_64.pkg.tar.zst", "linux-headers-7.3.11.arch1-1-x86_64.pkg.tar.zst",
                     "spotify-2-1-x86_64.pkg.tar.zst"])
    if driver:
        assert "brought=spotify\n" in r.stdout and "linux-" not in log
        assert "Linux stays at the version the driver was made for" in r.stdout
    else:
        assert "brought=linux linux-headers spotify\n" in r.stdout and "linux-7.3.11" in log
        assert "Linux stays" not in r.stdout


def test_a_newer_bombadil_on_the_stick_is_not_brought_along_as_a_program_from_the_stick(tmp_path):
    # The stick can take an update of the package (the laptop's update command serves one); the installed system starts
    # with the image's own copy, and a package reinstalled from the stick's cache would put the two out of step.
    r, log = replay_fixture(
        tmp_path, stick="base 1-1\\nbombadil 2026.11.13-1\\nspotify 2-1\\n", image="base 1-1\\nbombadil 2026.11.12-1\\n",
        cache_files=["bombadil-2026.11.13-1-any.pkg.tar.zst", "spotify-2-1-x86_64.pkg.tar.zst"])
    assert "brought=spotify" in r.stdout and "bombadil-2026" not in r.stdout + r.stderr
    assert "pacman -U --noconfirm --needed /var/cache/pacman/pkg/spotify-2-1-x86_64.pkg.tar.zst" in log
    assert "bombadil-2026" not in log


def test_when_only_bombadil_differs_nothing_is_replayed_and_pacman_is_not_run_in_the_new_system(tmp_path):
    r, log = replay_fixture(
        tmp_path, stick="base 1-1\\nbombadil 2026.11.13-1\\n", image="base 1-1\\nbombadil 2026.11.12-1\\n",
        cache_files=["bombadil-2026.11.13-1-any.pkg.tar.zst"])
    assert r.stdout.strip().endswith("brought=") and log == ""
    assert "Bringing" not in r.stdout + r.stderr
    # A package that only the stick has, named like it, is still a program from the stick.
    r, log = replay_fixture(
        tmp_path / "again", stick="base 1-1\\nbombadil-extras 1-1\\n", image="base 1-1\\n",
        cache_files=["bombadil-extras-1-1-any.pkg.tar.zst"])
    assert "brought=bombadil-extras" in r.stdout and "bombadil-extras-1-1-any.pkg.tar.zst" in log


def test_nothing_is_brought_when_the_stick_has_what_the_image_has(tmp_path):
    shims = tmp_path / "shims"
    shim(shims, "pacman", "printf 'base 1-1\\n'")
    shim(shims, "arch-chroot", "exit 9")
    r = sh(f'target="{tmp_path}"; image=/run/img; replay_stick_packages; echo "brought=${{stick_brought[*]:-}}"',
           env={"BOMBADIL_STICK_CACHE": str(tmp_path)}, path_first=shims)
    assert r.stdout.strip().endswith("brought=")


# -- the VM test scripts ---------------------------------------------------------------------------------------------

def test_the_vm_test_reads_serial_lines_that_end_in_a_carriage_return():
    # A serial console ends its lines with CR LF; a pattern anchored with a bare $ never matches them.
    text = (ROOT / "scripts/test-vm.sh").read_text()
    anchored = [ln for ln in text.splitlines() if "BOMBADIL-SMOKE: PASS" in ln and '$"' in ln]
    assert anchored, "the test no longer checks that the installs passed"
    assert all("[[:space:]]*$" in ln for ln in anchored), anchored


def test_the_installed_systems_own_restart_is_answered_at_grub_every_time_it_asks():
    text = (ROOT / "scripts/test-vm.sh").read_text()
    assert "seen > typed" in text  # not once per boot() call: the undo test restarts the machine by itself


def test_the_smoke_test_recognises_the_stick_refusal_by_its_own_words_not_by_a_phrase_other_messages_share():
    text = (BIN / "bombadil-smoke").read_text()
    assert "is the USB stick Bombadil started from" in text
    installer = INSTALL.read_text()
    assert "is the USB stick Bombadil started from" in installer


# -- the check at the end of an install -----------------------------------------------------------------

def _finished_install(tmp_path: Path, cryptomount: str | None, *, safe: bool = True):
    """A target that looks like a finished install, and the shims verify() asks for."""
    t = tmp_path / "target"
    for f in ("boot/vmlinuz-linux", "boot/initramfs-linux.img", "boot/initramfs-linux-fallback.img",
              "efi/EFI/BOOT/BOOTX64.EFI", "efi/grub/x86_64-efi/luks2.mod"):
        (t / f).parent.mkdir(parents=True, exist_ok=True)
        (t / f).write_text("x")
    lines = ["linux /@/boot/vmlinuz-linux root=UUID=1 rootflags=subvol=@",
             "initrd /@/boot/initramfs-linux.img", "initrd /@/boot/initramfs-linux-fallback.img"]
    if cryptomount:
        lines += ["\tinsmod luks2", f"\tcryptomount -u {cryptomount}", "\tset root='cryptouuid/x'"]
    if safe:   # what /etc/grub.d/11_bombadil_safe_graphics adds
        lines += ["menuentry 'Bombadil (safe graphics)' --class bombadil {",
                  *([f"\tcryptomount -u {cryptomount}"] if cryptomount else []),
                  "\tlinux\t/@/boot/vmlinuz-linux root=UUID=1 rootflags=subvol=@ quiet nomodeset",
                  "\tinitrd\t/@/boot/initramfs-linux.img", "}"]
    (t / "efi/grub").mkdir(parents=True, exist_ok=True)
    (t / "efi/grub/grub.cfg").write_text("\n".join(lines) + "\n")
    for m in ("good.ko.zst", "also-good.ko.zst"):
        (t / "usr/lib/modules/7.0/kernel" / m).parent.mkdir(parents=True, exist_ok=True)
        (t / "usr/lib/modules/7.0/kernel" / m).write_text("fine")
    shims = tmp_path / "shims"
    shim(shims, "btrfs", 'echo "ID 5 (FS_TREE)"')
    # zstd -tq FILE...: fails for a file whose text says it is damaged
    shim(shims, "zstd", 'rc=0; for f in "${@:2}"; do grep -q damaged "$f" && rc=1; done; exit $rc')
    return t, shims


LISTING = "etc/cryptsetup-keys.d/root.key\netc/crypttab\nusr/lib/systemd/systemd-cryptsetup"


@pytest.mark.parametrize("spelling", ["3fd2b9ec-88c2-4c23-b979-2aa13b001965", "3fd2b9ec88c24c23b9792aa13b001965"])
def test_the_check_accepts_the_disk_uuid_the_way_grub_writes_it_with_or_without_dashes(tmp_path, spelling):
    # grub-mkconfig writes the dashed form in cryptomount and the plain one in the root name; either opens the disk.
    t, shims = _finished_install(tmp_path, spelling)
    r = sh(f'target={t}; encrypt=yes; luks_uuid=3fd2b9ec-88c2-4c23-b979-2aa13b001965; '
           f'chroot_run() {{ printf "%s\\n" "{LISTING}"; }}; verify', path_first=shims, check=False)
    assert r.returncode == 0, r.stderr


def test_the_check_refuses_a_boot_loader_that_opens_another_disk(tmp_path):
    t, shims = _finished_install(tmp_path, "00000000-1111-2222-3333-444444444444")
    r = sh(f'target={t}; encrypt=yes; luks_uuid=3fd2b9ec-88c2-4c23-b979-2aa13b001965; '
           f'chroot_run() {{ printf "%s\\n" "{LISTING}"; }}; verify', path_first=shims, check=False)
    assert r.returncode != 0 and "different disk" in r.stderr


def test_the_check_wants_no_disk_to_be_opened_when_nothing_is_encrypted(tmp_path):
    t, shims = _finished_install(tmp_path, None)
    r = sh(f"target={t}; encrypt=no; verify", path_first=shims, check=False)
    assert r.returncode == 0, r.stderr


def test_the_check_looks_at_the_safe_graphics_entry_and_a_bad_one_does_not_stop_the_install(tmp_path):
    uuid = "3fd2b9ec-88c2-4c23-b979-2aa13b001965"
    want = "no working safe graphics entry"

    def verify(encrypt: str, *, edit=lambda text: text, safe: bool = True, name: str) -> subprocess.CompletedProcess:
        (tmp_path / name).mkdir()
        t, shims = _finished_install(tmp_path / name, uuid if encrypt == "yes" else None, safe=safe)
        cfg = t / "efi/grub/grub.cfg"
        cfg.write_text(edit(cfg.read_text()))
        r = sh(f'target={t}; encrypt={encrypt}; luks_uuid={uuid}; '
               f'chroot_run() {{ printf "%s\\n" "{LISTING}"; }}; verify', path_first=shims, check=False)
        assert r.returncode == 0, r.stderr
        return r

    for encrypt in ("no", "yes"):
        r = verify(encrypt, name=f"good-{encrypt}")
        assert want not in r.stdout + r.stderr
    assert want in (r := verify("no", safe=False, name="none")).stdout + r.stderr
    # An entry with a graphics driver in it, or one that starts another system, is no way out of a black screen.
    r = verify("no", edit=lambda c: c.replace(" nomodeset", ""), name="driver")
    assert want in r.stdout + r.stderr
    r = verify("no", edit=lambda c: c.replace("rootflags=subvol=@ quiet", "quiet"), name="root")
    assert want in r.stdout + r.stderr
    # On an encrypted disk it has to open the disk itself: the lines of the entry above are not run for it.
    r = verify("yes", edit=lambda c: "".join(c.rpartition(f"\tcryptomount -u {uuid}")[::2]), name="locked")
    assert want in r.stdout + r.stderr


def test_a_damaged_kernel_module_is_found_and_named_so_a_bad_stick_is_not_installed_from_twice(tmp_path):
    t, shims = _finished_install(tmp_path, None)
    (t / "usr/lib/modules/7.0/kernel/also-good.ko.zst").write_text("damaged")
    r = sh(f"target={t}; encrypt=no; verify_system", path_first=shims, check=False)
    assert r.returncode != 0
    assert "also-good.ko.zst" in r.stderr and "write it again" in r.stderr and "good.ko.zst) " not in r.stderr


def test_a_system_with_no_kernel_modules_is_not_a_finished_install(tmp_path):
    t, shims = _finished_install(tmp_path, None)
    shutil.rmtree(t / "usr")
    r = sh(f"target={t}; encrypt=no; verify_system", path_first=shims, check=False)
    assert r.returncode != 0 and "no kernel modules" in r.stderr


def test_the_system_is_checked_before_the_old_boot_files_of_a_refresh_are_deleted(tmp_path):
    # A bad stick must stop a refresh while the old system can still be put back, not after the EFI partition is emptied.
    t, shims = _finished_install(tmp_path, None)
    (t / "usr/lib/modules/7.0/kernel/good.ko.zst").write_text("damaged")
    for tool in ("grub-install", "arch-chroot"):
        shim(shims, tool, f'echo {tool} >>"{tmp_path}/calls"')
    (t / "efi/old-boot-file").write_text("old")
    (t / "etc/default").mkdir(parents=True)
    r = sh(f'target={t}; encrypt=no; mode=refresh; phase=aside; grub_defaults() {{ :; }}; chroot_run() {{ :; }}; boot', path_first=shims, check=False)
    assert r.returncode != 0 and "damaged" in r.stderr
    assert (t / "efi/old-boot-file").exists() and not (tmp_path / "calls").exists()


def test_the_initramfs_of_an_encrypted_disk_is_read_before_the_old_boot_files_go(tmp_path):
    t, shims = _finished_install(tmp_path, "3fd2b9ec-88c2-4c23-b979-2aa13b001965")
    r = sh(f'target={t}; encrypt=yes; chroot_run() {{ printf "%s\\n" "etc/crypttab"; }}; verify_system', path_first=shims, check=False)
    assert r.returncode != 0 and "no key for the disk" in r.stderr
    r = sh(f'target={t}; encrypt=yes; chroot_run() {{ printf "%s\\n" "{LISTING}"; }}; verify_system', path_first=shims, check=False)
    assert r.returncode == 0, r.stderr


# -- the install a person runs by hand ------------------------------------------------------------------

def _disk(path, size_gb, model, children=(), tran="sata"):
    return {"path": path, "size": size_gb * 1000**3, "type": "disk", "tran": tran, "model": model,
            "children": list(children)}


def _part(path, fstype, partlabel="", mount=None):
    return {"path": path, "type": "part", "fstype": fstype, "partlabel": partlabel, "mountpoints": [mount]}


DISKS = {"blockdevices": [
    _disk("/dev/nvme0n1", 512, "SAMSUNG MZVLB512", tran="nvme",
          children=[_part("/dev/nvme0n1p1", "vfat", "EFI system partition"), _part("/dev/nvme0n1p3", "ntfs", "Basic data partition")]),
    _disk("/dev/sda", 1000, "WD Blue", children=[_part("/dev/sda1", "vfat", "EFI"), _part("/dev/sda2", "crypto_LUKS", "Bombadil")]),
    _disk("/dev/sdb", 32, "Flash", tran="usb", children=[_part("/dev/sdb1", "iso9660", mount="/run/archiso/bootmnt")]),
]}


def guided_session(tmp_path, answers, disks=DISKS, then=""):
    """Run guided() with `answers` typed, and print what it decided: the plan, and the password as read back."""
    shims = tmp_path / "shims"
    shim(shims, "lsblk", f"cat <<'EOF'\n{json.dumps(disks)}\nEOF")
    shim(shims, "timedatectl", "echo UTC")   # the live system's zone, not that of the machine running the tests
    zones = tmp_path / "zoneinfo"
    for z in ("UTC", "Europe/Lisbon"):
        (zones / z).parent.mkdir(parents=True, exist_ok=True)
        (zones / z).write_bytes(b"TZif2" + b"\0" * 40)
    cmdline = tmp_path / "cmdline"
    cmdline.write_text("quiet\n")
    script = ('guided; echo "PLAN=$(cat "$plan_file")"; echo "MODE=$mode"; '
              'if [[ -n "$pw_fd" ]]; then IFS= read -r -u "$pw_fd" p; echo "PW=$p"; else echo "PW=none"; fi; ' + then)
    return sh(script, env={"BOMBADIL_ZONEINFO": str(zones), "BOMBADIL_CMDLINE_FILE": str(cmdline)},
              path_first=shims, input=answers, check=False)


def _decided(r):
    assert r.returncode == 0, r.stdout + r.stderr
    got = dict(line.split("=", 1) for line in r.stdout.splitlines() if line.startswith(("PLAN=", "MODE=", "PW=")))
    return json.loads(got["PLAN"]), got["MODE"], got["PW"]


def test_a_new_encrypted_install_asks_for_disk_password_zone_and_name_and_writes_the_plan(tmp_path):
    answers = "1\ncorrect horse\ncorrect horse\nEurope/Lisbon\nspare-laptop\n/dev/nvme0n1\n"
    plan, mode, pw = _decided(guided_session(tmp_path, answers))
    assert plan == {"disk": "/dev/nvme0n1", "mode": "fresh", "timezone": "Europe/Lisbon", "timezone_source": "chosen",
                    "hostname": "spare-laptop", "encrypt": True}
    assert mode == "fresh" and pw == "correct horse"


def test_the_plan_a_person_makes_is_one_the_plan_checker_accepts(tmp_path):
    answers = "1\nhunter22\nhunter22\nEurope/Lisbon\nspare-laptop\n/dev/nvme0n1\n"
    plan, _, _ = _decided(guided_session(tmp_path, answers))
    from bombadil import installplan
    zones = tmp_path / "zoneinfo"
    checked = installplan.validate(plan, carry_list=installplan.read_carry_list(ROOT / "install/carry.list"), zoneinfo=zones)
    assert checked["encrypt"] is True and checked["hostname"] == "spare-laptop"


def test_the_stick_is_listed_but_not_offered_and_the_disks_say_what_is_on_them(tmp_path):
    r = guided_session(tmp_path, "1\npw-one-two\npw-one-two\nUTC\n\n/dev/nvme0n1\n")
    assert "1)  /dev/nvme0n1  512 GB SAMSUNG MZVLB512: Windows is on it" in r.stdout
    assert "2)  /dev/sda  1.0 TB WD Blue: Bombadil is on it, encrypted" in r.stdout
    assert "/dev/sdb  32 GB Flash (USB): not offered, it is a Bombadil install image" in r.stdout


def test_the_time_zone_left_at_the_live_default_is_not_taken_as_a_choice(tmp_path):
    plan, _, _ = _decided(guided_session(tmp_path, "1\npw-one-two\npw-one-two\n\n\n/dev/nvme0n1\n"))
    assert (plan["timezone"], plan["timezone_source"]) == ("UTC", "unset")
    assert plan["hostname"]   # the computer's own suggestion, accepted


def test_no_password_needs_a_second_yes_and_then_means_no_encryption(tmp_path):
    answers = "1\n\nno\npw-one-two\npw-one-two\nUTC\nhost1\n/dev/nvme0n1\n"   # empty, "no", then a real one
    plan, _, pw = _decided(guided_session(tmp_path, answers))
    assert plan["encrypt"] is True and pw == "pw-one-two"
    plan, _, pw = _decided(guided_session(tmp_path, "1\n\nyes\nUTC\nhost1\n/dev/nvme0n1\n"))
    assert plan["encrypt"] is False and pw == "none"


def test_a_password_typed_twice_must_match_and_be_plain_text_the_boot_screen_can_read(tmp_path):
    answers = "1\nfirst-one\nsecond-one\nüberpass\nüberpass\nright-one\nright-one\nUTC\nhost1\n/dev/nvme0n1\n"
    r = guided_session(tmp_path, answers)
    plan, _, pw = _decided(r)
    assert pw == "right-one" and "different" in r.stdout and "ordinary symbols" in r.stdout


def test_a_password_typed_with_a_space_at_either_end_is_stored_with_it(tmp_path):
    # What is stored must be what will be typed at the boot screen, spaces included.
    answers = "1\n  two spaces \n  two spaces \nUTC\nhost1\n/dev/nvme0n1\n"
    _, _, pw = _decided(guided_session(tmp_path, answers))
    assert pw == "  two spaces "


def test_a_bad_disk_number_and_a_bad_zone_and_a_bad_name_are_asked_again(tmp_path):
    answers = "7\nx\n1\npw-one-two\npw-one-two\nMars/Olympus\nUTC\nBad Name\ngood-name\n/dev/nvme0n1\n"
    r = guided_session(tmp_path, answers)
    plan, _, _ = _decided(r)
    assert plan["disk"] == "/dev/nvme0n1" and plan["hostname"] == "good-name"
    assert "from 1 to 2" in r.stdout + r.stderr and "not a time zone" in r.stdout


def test_the_disk_is_only_erased_after_its_name_is_typed(tmp_path):
    r = guided_session(tmp_path, "1\npw-one-two\npw-one-two\nUTC\nhost1\nyes\n")
    assert r.returncode != 0 and "nothing was changed" in r.stderr and "PLAN=" not in r.stdout
    assert "ERASES everything on /dev/nvme0n1 (512 GB SAMSUNG MZVLB512: Windows is on it)" in r.stdout


def test_a_disk_that_already_has_bombadil_can_be_refreshed_with_its_own_password_and_no_other_questions(tmp_path):
    answers = "2\n1\nthe old password\n/dev/sda\n"
    plan, mode, pw = _decided(guided_session(tmp_path, answers))
    assert plan == {"disk": "/dev/sda", "mode": "refresh"}
    assert mode == "refresh" and pw == "the old password"


def test_a_disk_that_has_bombadil_can_also_be_erased_instead(tmp_path):
    answers = "2\n2\npw-one-two\npw-one-two\nUTC\nhost1\n/dev/sda\n"
    plan, mode, _ = _decided(guided_session(tmp_path, answers))
    assert mode == "fresh" and plan["encrypt"] is True


def test_with_no_disk_to_offer_it_says_so_and_changes_nothing(tmp_path):
    only_stick = {"blockdevices": [DISKS["blockdevices"][2]]}
    r = guided_session(tmp_path, "", disks=only_stick)
    assert r.returncode != 0 and "no disk here" in r.stderr


def test_a_single_disk_is_chosen_by_pressing_enter(tmp_path):
    one = {"blockdevices": [DISKS["blockdevices"][0]]}
    plan, _, _ = _decided(guided_session(tmp_path, "\npw-one-two\npw-one-two\nUTC\nhost1\n/dev/nvme0n1\n", disks=one))
    assert plan["disk"] == "/dev/nvme0n1"


# -- what the image holds for the installer alone is not copied to the disk ----------------------------------------

def test_the_copy_leaves_one_folder_out_and_keeps_everything_else_as_it_is(tmp_path):
    src, dst = tmp_path / "image", tmp_path / "target"
    for f in ("etc/hostname", "var/log/x", "var/lib/pacman/db", "var/lib/bombadil/repo/a.pkg",
              "var/lib/bombadil/drivers/nvidia/big.pkg", "var/lib/bombadil/.hidden", "var/lib/bombadil drivers/y"):
        (src / f).parent.mkdir(parents=True, exist_ok=True)
        (src / f).write_text(f)
    (src / "bin").symlink_to("usr/bin")
    os.link(src / "etc/hostname", src / "etc/same")
    (src / "var/lib/bombadil").chmod(0o710)
    (src / "var").chmod(0o751)
    os.utime(src / "var/lib/bombadil", (1_000_000_000, 1_000_000_000))
    os.utime(src / "var/log/x", (1_100_000_000, 1_100_000_000))
    dst.mkdir()
    sh(f'copy_without "{src}" "{dst}" var/lib/bombadil/drivers')
    names = {p.relative_to(src).as_posix() for p in src.rglob("*")}
    assert {p.relative_to(dst).as_posix() for p in dst.rglob("*")} == {
        n for n in names if n != "var/lib/bombadil/drivers" and not n.startswith("var/lib/bombadil/drivers/")}
    assert os.readlink(dst / "bin") == "usr/bin"
    assert (dst / "etc/same").stat().st_ino == (dst / "etc/hostname").stat().st_ino
    assert oct((dst / "var/lib/bombadil").stat().st_mode & 0o777) == "0o710"
    assert oct((dst / "var").stat().st_mode & 0o777) == "0o751"
    assert (dst / "var/lib/bombadil").stat().st_mtime == 1_000_000_000
    assert (dst / "var/log/x").stat().st_mtime == 1_100_000_000


def test_a_copy_that_fails_stops_the_install(tmp_path):
    (tmp_path / "image/var/lib/bombadil/drivers").mkdir(parents=True)
    (tmp_path / "image/etc").mkdir()
    (tmp_path / "target").mkdir()
    (tmp_path / "target/etc").write_text("a file in the way")
    r = sh(f'image="{tmp_path}/image"; target="{tmp_path}/target"; kernel=/dev/null; copy_system; echo went on', check=False)
    assert r.returncode != 0 and "went on" not in r.stdout


@pytest.mark.parametrize("with_sets", [True, False])
def test_the_drivers_and_the_live_sticks_own_units_do_not_reach_the_disk(tmp_path, with_sets):
    image, target = tmp_path / "image", tmp_path / "target"
    shutil.copytree(ROOT / "iso/airootfs", image, symlinks=True)
    (image / "usr/bin").mkdir(parents=True)
    (image / "usr/bin/tool").write_text("x")
    if with_sets:
        (image / "var/lib/bombadil/drivers/nvidia").mkdir(parents=True)
        (image / "var/lib/bombadil/drivers/nvidia/a.pkg.tar.zst").write_text("x")
    target.mkdir()
    sh(f'image="{image}"; target="{target}"; work="{tmp_path}"; mode=fresh; old=""; kernel="{image}/usr/bin/tool"; '
       'copy_system')
    assert (target / "usr/bin/tool").exists() and (target / "etc/pacman.d/mirrorlist").exists()
    left = [p.relative_to(target).as_posix() for p in target.rglob("*") if "live" in p.name or p.name == "drivers"]
    assert left == []


# -- the drivers only some computers need ----------------------------------------------------------------------------

LINE = {"nvidia": "nvidia\\tGeForce RTX 3060\\tNVIDIA's open driver\\n",
        "broadcom": "broadcom\\tBCM4360\\tBroadcom's own Wi-Fi driver\\n"}
SET_FILES = {"nvidia": ["egl-gbm", "nvidia-open", "nvidia-utils"], "broadcom": ["broadcom-wl-dkms", "dkms", "gcc"]}
ASKED_FOR = {"nvidia": "nvidia-open\nnvidia-utils\n", "broadcom": "broadcom-wl-dkms\n"}
RELEASE = "7.3.10-arch1-1"
# The new system as the driver step sees it: a list of packages, and a file for each module. `chroot_run` is what runs
# in it, and like the real one it reads its standard input.
FAKE_TARGET = r"""
chroot_run() {
  echo "$*" >>"$CALLS"; cat >/dev/null
  local db="$target/db" mods="$target/mods" f n
  case "$1 $2" in
    "pacman -U")
      [[ "${PACMAN_FAILS:-}" != early ]] || return 1
      for f in "$@"; do
        [[ "$f" == /var/cache/* ]] || continue
        [[ -f "$target$f" ]] || { echo "no such file $f"; return 1; }
        n=${f##*/}; echo "${n%-1-any.pkg.tar.zst}" >>"$db"
        case "$n" in
          nvidia-utils-*) echo 'blacklist nouveau' >"$target/usr/lib/modprobe.d/nvidia-utils.conf" ;;
          broadcom-wl-dkms-*) echo 'blacklist b43' >"$target/usr/lib/modprobe.d/broadcom-wl-dkms.conf" ;;
        esac
      done
      [[ "${PACMAN_FAILS:-}" != half ]] || { touch "$target/var/lib/pacman/db.lck"; return 1; }
      for n in ${MODULES_MADE:-}; do echo "${MODULES_FOR:-$RELEASE} SMP preempt" >"$mods/$n"; done ;;
    "pacman -Rn")
      [[ ! -e "$target/var/lib/pacman/db.lck" ]] || { echo "locked"; return 1; }
      [[ -z "${REMOVE_FAILS:-}" ]] || return 1
      for n in "${@:6}"; do sed -i "/^$n\$/d" "$db"; done ;;
    "modinfo -k") [[ "$3" == "$RELEASE" && -f "$mods/$6" ]] && cat "$mods/$6" ;;
    "bash -c") [[ -z "${DKMS_MAKES:-}" ]] || echo "$5 SMP preempt" >"$mods/$DKMS_MAKES" ;;
  esac
}
pacman() { [[ "$*" == "--dbpath $target/var/lib/pacman -Qq" ]] && cat "$target/db"; }
needed_drivers() { printf '%b' "$NEEDS"; return "${HARDWARE_RC:-0}"; }
df() { printf 'Avail\n%sM\n' "${FREE:-90000}"; }
"""


def drivers(tmp_path, needs: list[str], *, sets=("nvidia", "broadcom"), mode="fresh", before=("base", "linux"), **env):
    """add_drivers against that new system. Gives what it said, the calls it made in there, and the target."""
    target, image = tmp_path / "target", tmp_path / "image"
    for d in ("var/lib/pacman", "var/lib/bombadil", "var/cache/pacman/pkg", "usr/lib/modprobe.d", "mods"):
        (target / d).mkdir(parents=True, exist_ok=True)
    (target / "db").write_text("".join(f"{n}\n" for n in before))
    for s in sets:
        folder = image / "var/lib/bombadil/drivers" / s
        folder.mkdir(parents=True, exist_ok=True)
        for n in SET_FILES[s]:
            (folder / f"{n}-1-any.pkg.tar.zst").write_text("package")
        (folder / "packages").write_text(ASKED_FOR[s])
    calls = tmp_path / "calls"
    calls.write_text("")
    old = OLD_ROOT if mode == "refresh" else ""
    r = sh(f'{FAKE_TARGET}\ntarget="{target}"; image="{image}"; work="{tmp_path}/work"; mode={mode}; old="{old}"\n'
           f'kernel="{image}/usr/lib/modules/{RELEASE}/vmlinuz"\nadd_drivers\necho "added: ${{drivers_added[*]}}|"',
           env={"CALLS": str(calls), "RELEASE": RELEASE, "NEEDS": "".join(LINE.get(n, n) for n in needs),
                **{k: str(v) for k, v in env.items()}}, input="")
    return r.stdout + r.stderr, calls.read_text().splitlines(), target


NVIDIA_MODULES = "nvidia nvidia_modeset nvidia_drm"


def untouched(target: Path) -> None:
    """The new system as it was before: its packages, no driver switched off, no lock, nothing left in the cache."""
    assert (target / "db").read_text().split() == ["base", "linux"]
    assert list((target / "usr/lib/modprobe.d").iterdir()) == []
    assert not (target / "var/lib/pacman/db.lck").exists()
    assert list((target / "var/cache/pacman/pkg").iterdir()) == []


def test_a_computer_that_needs_no_driver_gets_none_and_hears_nothing_about_it(tmp_path):
    said, calls, target = drivers(tmp_path, [])
    assert said == "added: |\n" and calls == []
    untouched(target)


def test_the_driver_is_put_in_from_the_stick_and_named_with_the_device_it_is_for(tmp_path):
    said, calls, target = drivers(tmp_path, ["nvidia"], MODULES_MADE=NVIDIA_MODULES)
    assert "Adding the drivers this computer needs" in said and "added: nvidia|" in said
    assert "GeForce RTX 3060, so NVIDIA's open driver" in said
    install = calls[0].split()
    # From the files alone (-U, not -S), and every one of the set. The initramfs is made once, later.
    assert install[:4] == ["pacman", "-U", "--noconfirm", "--needed"]
    assert install[-3:] == [f"/var/cache/pacman/pkg/{n}-1-any.pkg.tar.zst" for n in SET_FILES["nvidia"]]
    hooks = Path(install[install.index("--hookdir") + 1])
    assert os.readlink(hooks / "90-mkinitcpio-install.hook") == "/dev/null"
    assert (target / "usr/lib/modprobe.d/nvidia-utils.conf").exists()
    # Half a gigabyte is not left in the package cache, and what the driver pulled in is not a program somebody chose.
    assert list((target / "var/cache/pacman/pkg").iterdir()) == []
    assert calls[-1] == "pacman -D --asdeps egl-gbm"


def test_both_drivers_go_in_when_both_are_needed(tmp_path):
    # What runs in the new system reads its input: the second line must not be lost to it.
    said, _, target = drivers(tmp_path, ["nvidia", "broadcom"], MODULES_MADE=NVIDIA_MODULES + " wl")
    assert "added: nvidia broadcom|" in said and "BCM4360, so Broadcom's own Wi-Fi driver" in said
    assert (target / "db").read_text().split() == ["base", "linux", *SET_FILES["nvidia"], *SET_FILES["broadcom"]]


@pytest.mark.parametrize("fails", ["early", "half"])
def test_a_driver_pacman_cannot_put_in_comes_out_again_and_the_install_goes_on(tmp_path, fails):
    said, _, target = drivers(tmp_path, ["nvidia"], PACMAN_FAILS=fails, MODULES_MADE=NVIDIA_MODULES)
    assert "NVIDIA's open driver could not be installed" in said and "the install goes on without it" in said
    assert 'type "this computer"' in said and "added: |" in said
    untouched(target)


@pytest.mark.parametrize("env", [
    {}, {"MODULES_MADE": "nvidia nvidia_modeset"}, {"MODULES_MADE": NVIDIA_MODULES, "MODULES_FOR": "7.3.9-arch1-1"}])
def test_a_driver_with_no_module_for_the_new_systems_kernel_does_not_leave_nouveau_switched_off(tmp_path, env):
    said, calls, target = drivers(tmp_path, ["nvidia"], **env)
    assert f"does not work with this version of Linux ({RELEASE})" in said and "added: |" in said
    untouched(target)
    # Exactly what came with the set is removed, by name: never "and what nothing needs any more".
    removed = next(c for c in calls if c.startswith("pacman -R")).split()
    assert removed[1] == "-Rn" and removed[-3:] == SET_FILES["nvidia"]


def test_when_pacman_cannot_remove_a_driver_either_the_kernels_own_is_on_again_all_the_same(tmp_path):
    said, _, target = drivers(tmp_path, ["nvidia"], REMOVE_FAILS="1")
    assert "added: |" in said and list((target / "usr/lib/modprobe.d").iterdir()) == []


def test_broadcoms_driver_is_built_for_the_new_systems_kernel_when_pacmans_hook_did_not(tmp_path):
    said, calls, _ = drivers(tmp_path / "a", ["broadcom"], DKMS_MAKES="wl")
    assert "added: broadcom|" in said
    build = "\n".join(calls)
    assert "dkms autoinstall -k" in build and "dkms add" in build and build.count(f"_ {RELEASE}") == 1
    # The hook built it: not a second time.
    said, calls, _ = drivers(tmp_path / "b", ["broadcom"], MODULES_MADE="wl")
    assert "added: broadcom|" in said and "autoinstall" not in "\n".join(calls)


def test_broadcoms_driver_that_does_not_build_leaves_the_kernels_own_wifi_drivers_on(tmp_path):
    said, _, target = drivers(tmp_path, ["broadcom"])
    assert "Broadcom's own Wi-Fi driver does not work with this version of Linux" in said and "added: |" in said
    untouched(target)


@pytest.mark.parametrize("why,kw,words", [
    ("no files", {"sets": ()}, "does not carry NVIDIA's open driver"),
    ("a full disk", {"FREE": 900}, "not room on the disk"),
    ("a list of packages that cannot be read", {"before": ()}, "list of packages cannot be read"),
])
def test_a_driver_that_cannot_go_in_is_not_begun(tmp_path, why, kw, words):
    said, calls, target = drivers(tmp_path, ["nvidia"], MODULES_MADE=NVIDIA_MODULES, **kw)
    assert words in said and "added: |" in said and calls == [], why
    assert list((target / "var/cache/pacman/pkg").iterdir()) == []


def test_a_computer_that_cannot_be_read_is_installed_with_the_drivers_linux_has(tmp_path):
    said, calls, _ = drivers(tmp_path / "a", [], HARDWARE_RC=1)
    assert "could not tell which drivers this computer needs" in said and "added: |" in said and calls == []
    # A set this version does not know is passed over.
    said, calls, _ = drivers(tmp_path / "b", ["other\\tX\\tY\\n"])
    assert "added: |" in said and calls == []


def test_the_drivers_a_refresh_brings_back_are_not_on_its_list_of_missing_programs(tmp_path):
    note = tmp_path / "target/var/lib/bombadil" / (OLD_ROOT.removeprefix("@.before-") + ".txt")
    note.parent.mkdir(parents=True)
    note.write_text("egl-gbm\nhtop\nnvidia-open\nnvidia-utils\n")
    drivers(tmp_path, ["nvidia"], mode="refresh", MODULES_MADE=NVIDIA_MODULES)
    assert note.read_text() == "htop\n"


def test_the_hardware_is_asked_through_bombadils_own_module(tmp_path):
    shim(tmp_path / "bin", "python3", 'echo "$PYTHONPATH $*"')
    out = sh("needed_drivers", path_first=tmp_path / "bin").stdout
    assert out.strip() == f"{ROOT / 'src'} -m bombadil.hardware --drivers"


def test_the_drivers_go_in_after_the_account_and_before_the_first_restore_point_and_the_boot_files():
    body = INSTALL.read_text().split("\nrun() {")[1].split("\n}\n")[0]
    order = ["configure", "prepare_home", "carry", "add_drivers", "snapper_setup", "boot", "verify", "record"]
    assert [s for s in (ln.strip() for ln in body.splitlines()) if s in order] == order


# -- the computer stays awake while it is installed ------------------------------------------------------------------

def test_the_computer_does_not_sleep_while_the_install_runs_and_may_again_after_it(tmp_path):
    # Like the real one: it holds the lock while the command it was given runs, and ends with it.
    shim(tmp_path / "bin", "systemd-inhibit", 'echo "$*" >"$T/args"; echo $$ >"$T/pid"\n'
         'while [[ "$1" == --* ]]; do shift; done\n"$@"')
    r = sh('exec 7< <(echo secret); stay_awake\n'
           'for _ in $(seq 100); do [[ -s "$T/pid" ]] && break; sleep 0.05; done; pid=$(cat "$T/pid")\n'
           'kill -0 "$pid" && echo held\n'
           # The password still comes on its descriptor, which running the script under systemd-inhibit would close.
           'read -r -u 7 line; echo "password: $line"\n'
           'may_sleep\nfor _ in $(seq 100); do kill -0 "$pid" 2>/dev/null || break; sleep 0.05; done\n'
           'kill -0 "$pid" 2>/dev/null || echo free\nmay_sleep; echo "rc $?"',
           env={"T": str(tmp_path)}, path_first=tmp_path / "bin")
    assert r.stdout.splitlines() == ["held", "password: secret", "free", "rc 0"], r.stderr
    args = (tmp_path / "args").read_text()
    assert "--what=sleep:idle:handle-lid-switch:handle-power-key:handle-suspend-key:shutdown" in args and "--mode=block" in args and "--who=Bombadil" in args
    # agentd knows the disk is being written by this reason, and refuses restart, shut down and undo while it is held.
    assert f"--why={procs.INSTALL_REASON}" in args


def test_a_computer_without_systemd_inhibit_is_installed_all_the_same(tmp_path):
    (tmp_path / "bin").mkdir()
    for tool in ("dirname", "readlink"):
        (tmp_path / "bin" / tool).symlink_to(shutil.which(tool))
    r = subprocess.run([shutil.which("bash"), "-c", f'source "{INSTALL}"; stay_awake; may_sleep; echo "rc $?"'],
                       env={"PATH": str(tmp_path / "bin")}, capture_output=True, text=True)
    assert r.stdout == "rc 0\n", r.stderr


def test_the_lock_is_taken_before_the_disk_is_touched_and_given_back_however_the_install_ends():
    text = INSTALL.read_text()
    body = text.split("\nrun() {")[1].split("\n}\n")[0]
    assert body.index("trap cleanup EXIT") < body.index("stay_awake") < body.index("refresh_open")
    assert "\n  may_sleep\n" in text.split("\ncleanup() {")[1].split("\n}\n")[0]


# -- the window of a run can go away -----------------------------------------------------------------------------

# The disk steps only say that they ran; the copy waits for a file, so the test does what it does in the middle of it.
STUBS = r"""
note() { echo "$*" >>"$T/steps"; }
guided() { :; }; load_plan() { disk=/dev/fake; mode=fresh; P_KIND=internal; version=test; }
read_password() { :; }; probe() { :; }; confirm() { :; }; stay_awake() { :; }
partition() { :; }; make_filesystem() { :; }; mount_root() { :; }
copy_system() { say "copying"; until [[ -e "$T/go" ]]; do sleep 0.05; done; [[ ! -e "$T/fail" ]] || return 3; note copied; }
mount_extras() { :; }; configure() { :; }; prepare_home() { :; }; carry() { :; }; add_drivers() { :; }
snapper_setup() { :; }; boot() { :; }; verify() { :; }; record() { :; }; snapshot() { :; }
replay_stick_packages() { :; }; runs_from_memory() { return 0; }; systemctl() { note "systemctl $*"; }
"""


class Terminal:
    """A program in a pseudo-terminal, as foot gives it one: closing it hangs the line up."""

    def __init__(self, argv: list[str], env: dict):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execvpe(argv[0], argv, env)
        self.seen, self.open = b"", True

    def shows(self, text: str, wait: float = 15.0) -> None:
        end = time.monotonic() + wait
        while text.encode() not in self.seen:
            assert time.monotonic() < end, self.seen.decode(errors="replace")
            if select.select([self.fd], [], [], 0.1)[0]:
                try:
                    self.seen += os.read(self.fd, 4096)
                except OSError:
                    raise AssertionError(self.seen.decode(errors="replace")) from None

    def type(self, keys: bytes) -> None:
        os.write(self.fd, keys)

    def close(self) -> None:
        if self.open:
            self.open = False
            os.close(self.fd)
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.pid, signal.SIGHUP)
            with contextlib.suppress(ChildProcessError):
                os.waitpid(self.pid, 0)


def eventually(check, wait: float = 15.0) -> None:
    end = time.monotonic() + wait
    while not check():
        assert time.monotonic() < end
        time.sleep(0.05)


class Staged:
    """The installer with its disk steps stubbed, run at terminals of the test's own, with a tmux server of its own."""

    def __init__(self, tmp_path: Path):
        main = 'if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then\n'
        text = INSTALL.read_text().replace("work=/run/bombadil-install", 'work="$T/work"')
        assert text.count(main) == 1
        self.dir = tmp_path
        self.script = tmp_path / "bombadil-install"
        self.script.write_text(text.replace(main, STUBS + main))
        self.sockets = tempfile.mkdtemp(prefix="tm-")     # short: a socket's path has a limit
        self.env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "TERM": "xterm-256color", "T": str(tmp_path),
                    "TMUX_TMPDIR": self.sockets, "BOMBADIL_INSTALL_LOG": str(tmp_path / "log"),
                    "BOMBADIL_TARGET": str(tmp_path / "mnt")}
        self.terminals: list[Terminal] = []

    def run(self, *args: str, **env: str) -> Terminal:
        self.terminals.append(Terminal(["bash", str(self.script), *args], {**self.env, **env}))
        return self.terminals[-1]

    def steps(self) -> list[str]:
        f = self.dir / "steps"
        return f.read_text().splitlines() if f.exists() else []

    def held(self) -> bool:
        r = subprocess.run(["tmux", "-L", procs.INSTALL_SESSION, "has-session", "-t", "=install"], env=self.env,
                           capture_output=True, check=False)
        return r.returncode == 0

    def end(self) -> None:
        for t in self.terminals:
            t.close()
        subprocess.run(["tmux", "-L", procs.INSTALL_SESSION, "kill-server"], env=self.env, capture_output=True, check=False)
        shutil.rmtree(self.sockets, ignore_errors=True)


@pytest.fixture
def staged(tmp_path):
    if not shutil.which("tmux"):
        pytest.skip("tmux is not installed")
    s = Staged(tmp_path)
    yield s
    s.end()


def test_closing_the_window_leaves_the_install_running_and_the_next_run_shows_it(staged):
    first = staged.run()
    first.shows("copying")
    first.close()
    (staged.dir / "go").touch()
    eventually(lambda: "copied" in staged.steps())
    assert staged.held() and "systemctl reboot" not in staged.steps()    # nobody pressed Enter

    again = staged.run()
    again.shows("press Enter to restart")
    again.type(b"\r")
    eventually(lambda: "systemctl reboot" in staged.steps())
    assert staged.steps().count("copied") == 1     # the same run, not a second one


def test_the_keys_that_would_stop_it_do_nothing_once_it_writes(staged):
    terminal = staged.run()
    terminal.shows("copying")
    terminal.type(b"\x03\x1a\x1c")     # Ctrl+C, Ctrl+Z, Ctrl+\
    time.sleep(0.5)
    (staged.dir / "go").touch()
    eventually(lambda: "copied" in staged.steps())


def test_a_run_that_fails_stays_to_be_read(staged):
    (staged.dir / "fail").touch()
    (staged.dir / "go").touch()
    terminal = staged.run()
    terminal.shows("Press Enter to close this.")
    assert b"The install stopped" in terminal.seen and staged.held()
    terminal.type(b"\r")
    eventually(lambda: not staged.held())


def test_a_second_run_with_arguments_says_they_were_not_used(staged):
    first = staged.run()
    first.shows("copying")
    first.close()
    again = staged.run("/dev/other")
    again.shows("was not used. Press Enter to see it.")
    again.type(b"\r")
    again.shows("copying")
    (staged.dir / "go").touch()
    eventually(lambda: "copied" in staged.steps())
    assert staged.steps().count("copied") == 1


@pytest.mark.skipif(not shutil.which("infocmp"), reason="infocmp is not installed")
def test_a_terminal_tmux_does_not_know_installs_where_it_is(staged):
    (staged.dir / "go").touch()
    staged.run("/dev/fake", TERM="no-such-terminal")
    eventually(lambda: "copied" in staged.steps())
    assert not staged.held()


def test_a_run_the_keyboard_is_not_with_is_not_stopped_for_the_keys(staged):
    (staged.dir / "go").touch()
    # `timeout` puts what it runs in a group of its own: stty from there would stop it where it stands.
    staged.terminals.append(Terminal(["bash", "-c", 'timeout 30 bash "$0" /dev/fake --yes; true', str(staged.script)],
                                     staged.env))
    eventually(lambda: "copied" in staged.steps())


@pytest.mark.parametrize("args, held", [
    ([], True),
    (["/dev/fake"], True),
    (["/dev/fake", "--yes"], False),            # a script's: it wants the exit status
    (["--plan", "plan.json"], False),
])
def test_only_a_run_somebody_started_moves_into_a_session(staged, tmp_path, args, held):
    shim(tmp_path / "bin", "tmux", '[[ "$3" != has-session ]] || exit 1\nprintf "%s\\n" "$@" >"$T/tmux-args"')
    (staged.dir / "go").touch()
    terminal = staged.run(*args, PATH=f"{tmp_path / 'bin'}:/usr/bin:/bin")
    asked = staged.dir / "tmux-args"
    if held:
        eventually(lambda: asked.exists() and str(staged.script) in asked.read_text())
        said = asked.read_text().splitlines()
        at = said.index("new-session")
        assert said[said.index("-L") + 1] == procs.INSTALL_SESSION and "BOMBADIL_INSTALL_HELD=1" in said[at:]
        assert said[said.index(str(staged.script)) + 1:] == args and not staged.steps()
    else:
        eventually(lambda: "copied" in staged.steps())
        assert not asked.exists()
    terminal.close()


# -- the safe graphics entry of the installed system ----------------------------------------------------------------

LINUX_10 = r"""#!/bin/sh
# What 10_linux writes, in its order: the plain entry, then the menu with every kernel.
[ -z "$GRUB_DISABLE_SUBMENU" ] || exit 1
echo "Found linux image: /boot/vmlinuz-linux" >&2
cat <<X
menuentry 'Bombadil Linux' --class bombadil \$menuentry_id_option 'gnulinux-simple-1' {
	load_video
	# savedefault: $GRUB_SAVEDEFAULT
	insmod luks2
	cryptomount -u 3fd2b9ec88c24c23b9792aa13b001965
	linux	/@/boot/vmlinuz-linux root=/dev/mapper/root rw rootflags=subvol=@ $GRUB_CMDLINE_LINUX $GRUB_CMDLINE_LINUX_DEFAULT
	initrd	/@/boot/intel-ucode.img /@/boot/initramfs-linux.img
}
submenu 'Advanced options for Bombadil Linux' {
	menuentry 'Bombadil Linux, with Linux linux (fallback initramfs)' {
		linux	/@/boot/vmlinuz-linux $GRUB_CMDLINE_LINUX
		initrd	/@/boot/initramfs-linux-fallback.img
	}
}
X
"""
GRUB_ENV = {"PATH": "/usr/bin:/bin", "GRUB_CMDLINE_LINUX": "audit=0",
            "GRUB_CMDLINE_LINUX_DEFAULT": "quiet vt.default_red=0x10"}


def safe_graphics(tmp_path, linux: str | None, **env) -> subprocess.CompletedProcess:
    folder = tmp_path / "grub.d"
    folder.mkdir(parents=True)
    shutil.copy(SAFE_GRAPHICS, folder)
    if linux is not None:
        shim(folder, "10_linux", "")
        (folder / "10_linux").write_text(linux)
    return subprocess.run([str(folder / SAFE_GRAPHICS.name)], capture_output=True, text=True, env={**GRUB_ENV, **env})


def test_the_safe_graphics_entry_is_the_normal_entry_without_a_graphics_driver(tmp_path):
    r = safe_graphics(tmp_path, LINUX_10, GRUB_SAVEDEFAULT="true", GRUB_DISABLE_SUBMENU="y")
    assert r.returncode == 0 and r.stderr == ""
    normal = subprocess.run([str(tmp_path / "grub.d/10_linux")], capture_output=True, text=True,
                            env={**GRUB_ENV, "GRUB_SAVEDEFAULT": "false"}).stdout.split("submenu")[0].splitlines()
    safe = r.stdout.splitlines()
    assert safe[0].startswith("menuentry 'Bombadil (safe graphics)' ")
    assert safe[0].endswith("$menuentry_id_option 'bombadil-safe-graphics' {")
    # Line for line the same disk, password, kernel and initramfs. It is never remembered as the entry to start.
    differ = [(a, b) for a, b in zip(normal[1:], safe[1:], strict=True) if a != b]
    assert len(differ) == 1 and "\tcryptomount -u 3fd2b9ec88c24c23b9792aa13b001965" in safe
    # nvidia does not look at nomodeset: its modules are named.
    # ...and bombadil.safe=1, so that a start with it is not taken for the last one that worked (recovery.py).
    assert differ[0][1] == differ[0][0] + " nomodeset module_blacklist=nvidia,nvidia_modeset,nvidia_drm,nvidia_uvm bombadil.safe=1"
    assert r.stdout.count("menuentry ") == 1 and r.stdout.endswith("}\n") and "submenu" not in r.stdout


@pytest.mark.parametrize("linux", [None, "#!/bin/sh\nexit 1\n", "#!/bin/sh\necho 'submenu {'\necho '}'\n",
                                   LINUX_10.split("submenu")[0].replace("\n}\n", "\n") + "X\n"],
                         ids=["none", "fails", "no plain entry", "half an entry"])
def test_no_safe_graphics_entry_is_better_than_no_menu(tmp_path, linux):
    # grub-mkconfig stops at a script that fails and refuses a menu with a bracket missing, and the install with it.
    r = safe_graphics(tmp_path, linux)
    assert (r.returncode, r.stdout) == (0, "")


def test_the_normal_entry_stays_the_first_one():
    # grub-mkconfig runs the files in name order and GRUB starts the first entry (GRUB_DEFAULT=0).
    names = sorted([p.name for p in (PAYLOAD / "etc/grub.d").iterdir()] + ["00_header", "10_linux", "20_linux_xen"])
    assert names.index("10_linux") + 1 == names.index(SAFE_GRAPHICS.name) and os.access(SAFE_GRAPHICS, os.X_OK)
    assert [n for n in names if n < "10_linux"] == ["000_bombadil_screen", "00_header"]


# -- the last words, and what a real laptop brings along --------------------------------------------------------------

@pytest.mark.parametrize("copied", [True, False])
def test_the_stick_is_taken_out_before_the_restart_only_when_nothing_runs_from_it(tmp_path, copied):
    shims = tmp_path / "shims"
    shim(shims, "mountpoint", f'[[ "$*" == *"/run/archiso/copytoram" ]] && exit {0 if copied else 1}; exit 1')
    assert (sh("runs_from_memory", path_first=shims, check=False).returncode == 0) is copied
    assert INSTALL.read_text().count("if runs_from_memory; then") == 2


def test_broadcoms_compiler_keeps_the_libraries_it_was_made_with(tmp_path):
    r, log = replay_fixture(
        tmp_path, stick="base 1-1\\nlibgcc 16.3-1\\nlibstdc++ 16.3-1\\nspotify 2-1\\n",
        image="base 1-1\\nlibgcc 16.2-1\\nlibstdc++ 16.2-1\\n", drivers="broadcom",
        cache_files=["libgcc-16.3-1-x86_64.pkg.tar.zst", "libstdc++-16.3-1-x86_64.pkg.tar.zst",
                     "spotify-2-1-x86_64.pkg.tar.zst"])
    assert "brought=spotify\n" in r.stdout and "libgcc" not in log and "libstdc" not in log


def test_with_the_disk_behind_intels_raid_mode_it_says_where_to_look(tmp_path):
    s = fake_sys.Sys(tmp_path / "s")
    s.pci("00:17.0", 0x8086, 0x282A, 0x0104, "ahci")
    (s.root / "block").mkdir(parents=True, exist_ok=True)
    shims = tmp_path / "shims"
    shim(shims, "lsblk", f"cat <<'EOF'\n{json.dumps({'blockdevices': [DISKS['blockdevices'][2]]})}\nEOF")
    r = sh("guided", env={"BOMBADIL_SYS": str(s.root), "BOMBADIL_CMDLINE_FILE": "/dev/null"}, path_first=shims,
           input="", check=False)
    assert r.returncode != 0 and "no disk here" in r.stderr and "AHCI" in r.stderr


def kept_root(top, stamp, marker, *, kernel=True):
    """A root an undo or a way back kept aside."""
    d = top / f"@.undone-{stamp}"
    (d / "boot").mkdir(parents=True)
    if kernel:
        (d / "boot/vmlinuz-linux").write_text("kernel")
    (d / "marker").write_text(marker)
    return d


def test_undone_puts_back_what_the_last_way_back_took_away(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    kept_root(top, "20260930-100000", "an older one")
    kept_root(top, "20261001-100000", "the one before the way back")
    r, after = run_rollback(tmp_path, top, shims, "undone")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "the one before the way back"
    # Nothing is lost: the current root is kept in turn, and the older one stays where it was.
    kept = sorted((p / "marker").read_text() for p in after.iterdir() if p.name.startswith("@.undone-"))
    assert kept == ["an older one", "current"]


def test_undone_is_refused_when_nothing_was_undone_or_the_kept_root_cannot_start(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    r, _ = run_rollback(tmp_path, top, shims, "undone")
    assert r.returncode == 1 and "nothing was undone" in r.stderr
    kept_root(top, "20261001-100000", "no kernel", kernel=False)
    r, after = run_rollback(tmp_path, top, shims, "undone")
    assert r.returncode == 1 and "no kernel" in r.stderr and (after / "@/marker").read_text() == "current"


def test_the_way_back_in_the_initramfs_needs_no_date_and_names_what_it_keeps_in_utc(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    shim(shims, "date", f'touch "{tmp_path}/date-was-run"; exit 127')   # the initramfs has no date command
    r, after = run_rollback(tmp_path, top, shims, "12")
    assert r.returncode == 0, r.stderr
    assert not (tmp_path / "date-was-run").exists() and (after / "@/marker").read_text() == "snapshot 12"
    [kept] = [p.name for p in after.iterdir() if p.name.startswith("@.undone-")]
    assert re.fullmatch(r"@\.undone-\d{8}-\d{6}", kept), kept


def test_putting_back_the_system_from_before_a_refresh_stops_the_boot_menus_count(tmp_path):
    top, shims = rollback_fixture(tmp_path)
    old = old_system(top, "20261001-100000", "old")
    (old / "var/lib/bombadil/recovery").mkdir(parents=True)
    (old / "var/lib/bombadil/recovery/armed").write_text("x")
    r, after = run_rollback(tmp_path, top, shims, "refresh")
    assert r.returncode == 0, r.stderr
    assert (after / "@/marker").read_text() == "old" and not (after / "@/var/lib/bombadil/recovery/armed").exists()


@pytest.mark.parametrize("root, written", [("/@", True), ("/@.undone-20261001-100000", False)])
def test_the_pacman_hook_does_not_write_a_menu_from_a_root_that_was_put_away(tmp_path, root, written):
    shims = tmp_path / "shims"
    cfg = tmp_path / "grub.cfg"
    cfg.write_text("# the menu that is there\n")
    shim(shims, "mountpoint", "exit 0")
    shim(shims, "findmnt", f"echo {root}")
    shim(shims, "grub-editenv", ':')
    shim(shims, "grub-mkconfig", f'touch "{tmp_path}/ran"; echo "# new" >"$2"')
    r = subprocess.run(["bash", str(GRUB_CONFIG), "--if-installed"], capture_output=True, text=True,
                       env={"PATH": f"{shims}:/usr/bin:/bin", "BOMBADIL_GRUB_CFG": str(cfg)})
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "ran").exists() == written
