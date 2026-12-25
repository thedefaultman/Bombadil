"""The stretch between the boot loader and the desk: a quiet console in the design system's ground.

The live system's boot entry and an installed system's GRUB drop-in carry the same kernel parameters,
and both are the output of scripts/console-palette.py. greetd keeps Hyprland's start-up text off
the console. Hyprland's own background is the opaque ground, not clear. The safe graphics entry is the same start
without a graphics driver, and greetd waits for the driver in every other.
"""

import importlib.util
import os
import re
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

import pytest
from payload import HYPR_LUA, PAYLOAD
from qml_theme import THEME

ROOT = Path(__file__).resolve().parents[1]
ISO = ROOT / "iso"
ENTRIES = ISO / "efiboot" / "loader" / "entries"
GRUB_DROPINS = PAYLOAD / "etc" / "default" / "grub.d"
DROPIN = GRUB_DROPINS / "zz-bombadil-console.cfg"
WAIT = PAYLOAD / "usr/share/bombadil/greetd/wait-for-graphics"
UDEV_NVIDIA = PAYLOAD / "usr/lib/udev/rules.d/80-bombadil-nvidia-power.rules"
NVIDIA_POWER = PAYLOAD / "usr/share/bombadil/nvidia-power"


def palette_script():
    spec = importlib.util.spec_from_file_location("console_palette", ROOT / "scripts" / "console-palette.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def kernel_options(text):
    """The kernel parameters a boot entry or a GRUB drop-in sets, as one string."""
    m = re.search(r"^options\s+(.*)$", text, re.MULTILINE) \
        or re.search(r'^GRUB_CMDLINE_LINUX_DEFAULT="(.*)"$', text, re.MULTILINE)
    assert m, text
    return m.group(1)


def colour_params(options):
    return re.findall(r"vt\.default_(?:red|grn|blu)=\S+", options)


QUIET = ("quiet", "loglevel=3", "systemd.show_status=error", "rd.udev.log_level=3",
         "vt.global_cursor_default=0", "logo.nologo")


def test_the_palette_is_the_design_systems_with_the_ground_as_colour_zero():
    pal = palette_script()
    cols = dict(enumerate(pal.colours()))
    assert len(cols) == 16
    # colour 0 is the console's background, 7 its text: the desk's ground and primary ink
    assert cols[0][1] == THEME["bg"][1:] and cols[7][1] == THEME["fg"][1:]
    # status colours are the system's
    status = tuple(THEME[k][1:] for k in ("bad", "good", "warn", "info"))
    assert (cols[1][1], cols[2][1], cols[3][1], cols[4][1]) == status
    params = pal.parameters()
    for name in ("red", "grn", "blu"):
        values = re.search(rf"vt\.default_{name}=(\S+)", params).group(1).split(",")
        assert len(values) == 16 and all(re.fullmatch(r"0x[0-9a-f]{2}", v) for v in values)
    assert re.search(r"vt\.default_red=0x10,", params) and re.search(r"vt\.default_grn=0x12,", params) \
        and re.search(r"vt\.default_blu=0x14,", params)


def test_the_live_boot_entry_is_quiet_and_in_the_ground_colour():
    options = kernel_options((ENTRIES / "01-bombadil.conf").read_text())
    for want in QUIET[1:]:
        assert want in options.split(), want
    # Without the word "quiet": the stick is copied into memory first, a minute or more, and archiso says so only then.
    assert "quiet" not in options.split()
    assert " ".join(colour_params(options)) == palette_script().parameters()


def test_the_serial_smoke_entries_keep_their_kernel_output():
    # They are read on the serial console by the VM tests: no quiet, no palette.
    for name in ("02-bombadil-serial.conf", "03-bombadil-install-test.conf"):
        options = kernel_options((ENTRIES / name).read_text()).split()
        assert "quiet" not in options and not colour_params(" ".join(options)), name


def test_an_installed_system_gets_the_same_parameters_from_a_grub_drop_in():
    options = kernel_options(DROPIN.read_text())
    assert options.startswith("$GRUB_CMDLINE_LINUX_DEFAULT ")   # adds to the line, never replaces it
    for want in QUIET:
        assert want in options.split(), want
    assert " ".join(colour_params(options)) == palette_script().parameters()
    live = kernel_options((ENTRIES / "01-bombadil.conf").read_text())
    assert options.split()[1] == "quiet" and [p for p in options.split()[2:]] == [p for p in live.split()[live.split().index("loglevel=3"):]]


def test_the_grub_drop_in_adds_to_the_line_and_sorts_after_every_other_drop_in():
    # grub-mkconfig sources /etc/default/grub, then each /etc/default/grub.d/*.cfg in name order.
    names = sorted(p.name for p in GRUB_DROPINS.glob("*.cfg"))
    assert names[-1] == DROPIN.name
    for base in ('"loglevel=3 quiet"', '""'):
        out = subprocess.run(
            ["sh", "-c",
             f'GRUB_CMDLINE_LINUX_DEFAULT={base}; . {DROPIN}; printf %s "$GRUB_CMDLINE_LINUX_DEFAULT"'],
            capture_output=True, text=True, check=True).stdout
        assert out.strip().startswith(base.strip('"')) and "vt.default_red=0x10," in out
        assert out.count("quiet") == base.count("quiet") + 1


def test_the_installer_copies_the_live_etc_so_the_drop_in_arrives_with_it():
    # bombadil-install copies the image (or, with none mounted, the running system), /etc/default/grub.d
    # included, and removes only the files it names.
    script = (PAYLOAD / "usr" / "bin" / "bombadil-install").read_text()
    copy = script.split("copy_system() {")[1].split("\n}\n")[0]
    after_copy = copy.split('cp -a "$image/." "$target/"')[1]
    assert 'cp -a "$image/." "$target/"' in copy and "cp -ax /. " in copy and "grub.d" not in after_copy


def test_greetd_keeps_hyprlands_start_up_text_off_the_console():
    cfg = tomllib.loads((PAYLOAD / "usr" / "share" / "bombadil" / "greetd" / "config.toml").read_text())
    assert cfg["terminal"]["vt"] == 1
    for session in ("default_session", "initial_session"):
        command = cfg[session]["command"]
        assert "start-hyprland" in command and "systemd-cat" in command, (session, command)
        assert "--path /usr/share/bombadil/greetd/run-hyprland'" in command, (session, command)
        assert cfg[session]["user"] == "user"


def test_hyprlands_own_background_is_the_opaque_ground():
    # 0xAARRGGBB: 0x101214 has alpha 00, which Hyprland draws as black (the desk was black on every boot).
    lua = HYPR_LUA.read_text()
    m = re.search(r"^\s*background_color\s*=\s*0x([0-9a-fA-F]{8})\b", lua, re.MULTILINE)
    assert m, "background_color must be a 0xAARRGGBB number"
    assert m.group(1).lower() == "ff" + THEME["bg"][1:]


# -- a screen that stays black: the safe graphics entry ----------------------------------------------------------

def test_the_safe_graphics_entry_is_the_normal_one_without_a_graphics_driver():
    first = (ENTRIES / "01-bombadil.conf").read_text()
    safe = (ENTRIES / "10-bombadil-safe-graphics.conf").read_text()
    assert kernel_options(safe).split().count("nomodeset") == 1
    # The same kernel, initramfs and quiet console: only the title, the place in the menu and that one word differ.
    as_first = safe.replace("Bombadil (safe graphics)", "Bombadil").replace("sort-key 10", "sort-key 01") \
        .replace(" nomodeset ", " ")
    assert as_first == first and re.search(r"^title +Bombadil \(safe graphics\)$", safe, re.MULTILINE)


def test_pressing_nothing_starts_the_first_entry():
    loader = (ISO / "efiboot/loader/loader.conf").read_text().split()
    assert loader[loader.index("default") + 1] == "01-bombadil.conf"
    assert 0 < int(loader[loader.index("timeout") + 1]) <= 5


# -- greetd waits for the graphics driver ------------------------------------------------------------------------

INTEL, AMD, NVIDIA, VIRTIO = ("pci:v00008086d00009A49", "pci:v00001002d0000164E", "pci:v000010DEd00002503",
                              "pci:v00001AF4d00001050")
# What modprobe -R names for each, in the order it does.
MODULES = {INTEL: ["i915", "xe"], AMD: ["amdgpu"], NVIDIA: ["nouveau", "nvidia-drm", "nvidia"], VIRTIO: ["virtio_pci"]}


class Machine:
    """A made-up /sys and a modprobe that knows MODULES and a blacklist, for wait-for-graphics."""

    def __init__(self, tmp_path: Path):
        self.sys, self.bin, self.cmdline = tmp_path / "sys", tmp_path / "bin", tmp_path / "cmdline"
        (self.sys / "bus/pci/devices").mkdir(parents=True)
        (self.sys / "class/drm").mkdir(parents=True)
        (self.sys / "module").mkdir()
        self.cmdline.write_text("BOOT_IMAGE=/vmlinuz root=UUID=1 quiet\n")
        self.bin.mkdir()
        self.blacklist: set[str] = set()
        self.modprobe()

    def modprobe(self) -> None:
        cases = ""
        for alias, names in MODULES.items():
            all_of_them = "".join(f"echo {n}; " for n in names)
            files = "".join(f"echo insmod /lib/modules/7/kernel/{n}.ko.zst; " for n in names if n not in self.blacklist)
            cases += f'"-qR {alias}"*) {all_of_them};;\n'
            cases += f'"-bqD {alias}"*) echo insmod /lib/modules/7/video.ko.zst; {files};;\n'
        body = f'#!/bin/bash\necho "$*" >>"{self.bin}/calls"\ncase "$*" in\n{cases}*) exit 1 ;;\nesac\n'
        (self.bin / "modprobe").write_text(body.replace("; ;;", " ;;"))
        (self.bin / "modprobe").chmod(0o755)

    def gpu(self, alias: str, slot: str = "0000:01:00.0", cls: str = "0x030000", driver: str = "") -> Path:
        dev = self.sys / "devices/pci0000:00" / slot
        dev.mkdir(parents=True)
        (dev / "class").write_text(cls + "\n")
        (dev / "modalias").write_text(alias + "sv00001043sd00008827bc03sc00i00\n")
        (self.sys / "bus/pci/devices" / slot).symlink_to(dev)
        if driver:
            (dev / "driver").symlink_to(f"../../../bus/pci/drivers/{driver}")
        return dev

    def card(self, name: str, device: Path) -> None:
        (device / "drm" / name).mkdir(parents=True)
        (device / "drm" / name / "device").symlink_to("../..")
        (self.sys / "class/drm" / name).symlink_to(device / "drm" / name)
        # What hangs off a card is listed beside it, and is no card.
        (self.sys / "class/drm" / f"{name}-eDP-1").symlink_to(device / "drm" / name)

    def firmware_card(self, under: Path | None = None) -> Path:
        """The firmware's picture. The kernel hangs it under the controller that shows it, when it can tell which
        (drivers/firmware/sysfb.c): /sys/devices/pci0000:00/0000:00:02.0/simple-framebuffer.0/drm/card0."""
        device = (under or self.sys / "devices/platform") / "simple-framebuffer.0"
        self.card("card0", device)
        return device

    def module(self, name: str, state: str | None) -> None:
        (self.sys / "module" / name).mkdir(exist_ok=True)
        if state is not None:
            (self.sys / "module" / name / "initstate").write_text(state + "\n")

    def start(self, limit: int = 8) -> subprocess.Popen:
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "BOMBADIL_SYS": str(self.sys),
               "BOMBADIL_CMDLINE_FILE": str(self.cmdline), "BOMBADIL_GRAPHICS_WAIT": str(limit)}
        return subprocess.Popen(["bash", str(WAIT)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def wait(self, limit: int = 8) -> tuple[float, str]:
        """How long it held greetd back, and what it wrote in the journal."""
        began = time.monotonic()
        run = self.start(limit)
        out, err = run.communicate(timeout=30)
        assert run.returncode == 0 and err == "", err
        return time.monotonic() - began, out


def at_once(result: tuple[float, str]) -> bool:
    # It says nothing when it did not wait: that is the check, and the time only has to be under a real wait's.
    return result[1] == "" and result[0] < 5


def test_greetd_waits_for_the_graphics_driver_and_starts_whatever_comes_of_it():
    conf = (PAYLOAD / "usr/lib/systemd/system/greetd.service.d/bombadil.conf").read_text().splitlines()
    assert "ExecStartPre=-/usr/share/bombadil/greetd/wait-for-graphics" in conf
    assert conf[-2:] == ["ExecStart=", "ExecStart=/usr/bin/greetd -c /usr/share/bombadil/greetd/config.toml"]
    assert os.access(WAIT, os.X_OK) and os.access(NVIDIA_POWER, os.X_OK)
    assert re.search(r'^limit="\$\{BOMBADIL_GRAPHICS_WAIT:-8\}"', WAIT.read_text(), re.MULTILINE)


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck is not installed")
@pytest.mark.parametrize("script", [WAIT, NVIDIA_POWER], ids=lambda p: p.name)
def test_the_graphics_scripts_pass_shellcheck(script):
    subprocess.run(["shellcheck", str(script)], check=True)


def test_a_vm_whose_card_is_there_does_not_wait_and_asks_nothing(tmp_path):
    m = Machine(tmp_path)
    m.card("card0", m.gpu(VIRTIO, driver="virtio-pci") / "virtio0")
    assert at_once(m.wait()) and not (m.bin / "calls").exists()


def test_a_driver_on_its_way_is_waited_for_until_it_has_the_screen(tmp_path):
    m = Machine(tmp_path)
    m.blacklist = {"nouveau"}
    m.modprobe()
    gpu = m.gpu(NVIDIA)
    firmware = m.firmware_card(under=gpu)
    run = m.start()
    # The first module is up and the second, which makes the card, is not: still coming, however long that takes.
    m.module("nvidia", "live")
    time.sleep(1.6)
    assert run.poll() is None
    m.module("nvidia_drm", "coming")
    time.sleep(0.3)
    assert run.poll() is None
    # It takes the firmware's picture away, and then has a card of its own.
    for name in ("card0", "card0-eDP-1"):
        (m.sys / "class/drm" / name).unlink()
    shutil.rmtree(firmware)
    time.sleep(0.3)
    assert run.poll() is None
    m.card("card1", gpu)
    out, err = run.communicate(timeout=5)
    assert run.returncode == 0 and err == "" and out.startswith("The graphics driver was ready after ")


@pytest.mark.parametrize("where", ["the chip that shows it", "nowhere in particular"])
def test_a_driver_that_never_comes_holds_greetd_back_no_longer_than_the_limit(tmp_path, where):
    m = Machine(tmp_path)
    gpu = m.gpu(AMD)
    m.firmware_card(under=gpu if where == "the chip that shows it" else None)
    took, out = m.wait(limit=2)
    assert 1 <= took < 6 and out == "No graphics driver took the screen in 2 s; starting without one\n"


def test_safe_graphics_starts_at_once(tmp_path):
    m = Machine(tmp_path)
    m.firmware_card(under=m.gpu(AMD))
    m.cmdline.write_text("root=UUID=1 nomodeset module_blacklist=nvidia quiet\n")
    assert at_once(m.wait())
    m.cmdline.write_text("nomodeset\n")
    assert at_once(m.wait())


@pytest.mark.parametrize("why", ["no driver", "blacklisted", "no controller", "a virtual machine has it",
                                 "no modalias"])
def test_a_controller_no_driver_will_claim_is_not_waited_for(tmp_path, why):
    m = Machine(tmp_path)
    if why == "no driver":
        gpu = m.gpu("pci:v00001A03d00009999")
    elif why == "blacklisted":
        m.blacklist = {"amdgpu"}
        m.modprobe()
        gpu = m.gpu(AMD)
    elif why == "a virtual machine has it":
        gpu = m.gpu(AMD, driver="vfio-pci")
    elif why == "no modalias":
        gpu = m.gpu(AMD)
        (gpu / "modalias").unlink()
    else:
        gpu = m.gpu(AMD, cls="0x020000")   # not a display controller
    m.firmware_card(under=gpu)
    assert at_once(m.wait())


def test_a_driver_that_is_up_and_made_no_card_is_given_a_second_and_no_more(tmp_path):
    # Two drivers for one chip (i915 and xe) both load, and an old driver may not take a chip it has the name of. One of
    # them is built into the kernel here, which has no initstate.
    m = Machine(tmp_path)
    m.firmware_card(under=m.gpu(INTEL))
    m.module("i915", "live")
    m.module("xe", None)
    took, out = m.wait()
    assert 0.9 <= took < 6 and out.startswith("No graphics driver took the screen in ")


def test_a_laptop_with_two_chips_starts_on_the_one_that_is_up(tmp_path):
    # The built-in chip's driver is in the initramfs and has the screen. The other chip's card joins a running desktop.
    m = Machine(tmp_path)
    m.card("card1", m.gpu(INTEL, slot="0000:00:02.0", driver="i915"))
    m.gpu(NVIDIA, slot="0000:01:00.0", cls="0x030200")
    assert at_once(m.wait())


def test_the_firmwares_screen_beside_a_real_one_is_still_waited_on(tmp_path):
    m = Machine(tmp_path)
    m.card("card1", m.gpu(INTEL, slot="0000:00:02.0", driver="i915"))
    m.firmware_card(under=m.gpu(NVIDIA, slot="0000:01:00.0"))
    _, out = m.wait(limit=1)
    assert "starting without one" in out


# -- NVIDIA's power in a laptop ----------------------------------------------------------------------------------

def test_an_nvidia_chip_may_turn_itself_off_when_nvidias_driver_has_it():
    rules = [ln for ln in UDEV_NVIDIA.read_text().splitlines() if ln and not ln.startswith("#")]
    bind, unbind = rules
    # nouveau looks after itself, and only a chip of NVIDIA's is touched.
    for want in ('ACTION=="add|bind"', 'SUBSYSTEM=="pci"', 'DRIVER=="nvidia"', 'ATTR{vendor}=="0x10de"',
                 'ATTR{class}=="0x03*"', 'ATTR{power/control}="auto"', 'RUN+="/usr/share/bombadil/nvidia-power %k"'):
        assert want in bind, want
    for want in ('ACTION=="unbind"', 'ATTR{vendor}=="0x10de"', 'ATTR{class}=="0x03*"', 'ATTR{power/control}="on"'):
        assert want in unbind, want


def test_the_parts_beside_the_nvidia_chip_may_turn_off_too_and_no_other_device_is_touched(tmp_path):
    devices = tmp_path / "bus/pci/devices"
    names = ["0000:01:00.0", "0000:01:00.1", "0000:01:00.2", "0000:01:00.3", "0000:01:01.1", "0000:00:1f.3",
             "0000:02:00.1"]
    for n in names:
        (devices / n / "power").mkdir(parents=True)
        (devices / n / "power/control").write_text("on\n")
    (devices / "0000:01:00.4").mkdir()   # one without power management
    env = {"PATH": "/usr/bin:/bin", "BOMBADIL_SYS": str(tmp_path)}
    r = subprocess.run([str(NVIDIA_POWER), "0000:01:00.0"], env=env, capture_output=True, text=True)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    changed = [n for n in names if (devices / n / "power/control").read_text() == "auto\n"]
    assert changed == ["0000:01:00.1", "0000:01:00.2", "0000:01:00.3"]


# -- after a crash of Hyprland ---------------------------------------------------------------------------------

RUN_HYPRLAND = PAYLOAD / "usr/share/bombadil/greetd/run-hyprland"


def hyprland_gets(tmp_path, *args, runtime=True):
    """The arguments Hyprland is started with when start-hyprland starts run-hyprland with these."""
    shims = tmp_path / "shims"
    shims.mkdir(exist_ok=True)
    (shims / "Hyprland").write_text('#!/bin/sh\n[ $# -eq 0 ] || printf "%s\\n" "$@"\n')
    (shims / "Hyprland").chmod(0o755)
    env = {"PATH": f"{shims}:/usr/bin:/bin"}
    if runtime:
        env["XDG_RUNTIME_DIR"] = str(tmp_path / "run")
        if not (tmp_path / "run").exists():
            (tmp_path / "run").mkdir()
    r = subprocess.run([str(RUN_HYPRLAND), *args], env=env, capture_output=True, text=True, check=True, timeout=30)
    return r.stdout.splitlines()


def test_hyprland_is_started_as_start_hyprland_asks(tmp_path):
    assert hyprland_gets(tmp_path, "--watchdog-fd", "4") == ["--watchdog-fd", "4"]
    assert not (tmp_path / "run/bombadil/crashes").exists()


def test_after_a_crash_bombadils_own_desktop_comes_back_until_it_keeps_crashing(tmp_path):
    asked = ("--watchdog-fd", "4", "--safe-mode", "--locked")
    own = ["--watchdog-fd", "4", "--locked"]
    assert [hyprland_gets(tmp_path, *asked) for _ in range(4)] == [own, own, list(asked), list(asked)]
    # Ten minutes later the crashes of then are forgotten.
    crashes = tmp_path / "run/bombadil/crashes"
    crashes.write_text("".join(f"{int(at) - 700}\n" for at in crashes.read_text().split()))
    assert hyprland_gets(tmp_path, *asked) == own
    assert len(crashes.read_text().split()) == 1


def test_a_crash_that_cannot_be_counted_gets_the_safe_mode_that_was_asked_for(tmp_path):
    assert hyprland_gets(tmp_path, "--safe-mode", runtime=False) == ["--safe-mode"]
    (tmp_path / "run").write_text("a file, so no folder can be made in it")
    assert hyprland_gets(tmp_path, "--safe-mode") == ["--safe-mode"]


def test_a_config_that_never_comes_up_gets_safe_mode_the_third_time(tmp_path):
    starts, plain = tmp_path / "run/bombadil/starts", ("--watchdog-fd", "4")
    # greetd starts it again each time it ends before it is up; the third time it is safe mode, on a fresh boot too.
    assert [hyprland_gets(tmp_path, *plain) for _ in range(3)] == [list(plain), list(plain), [*plain, "--safe-mode"]]
    # And the count begins again, so a config that was put right is tried.
    assert not starts.exists() and hyprland_gets(tmp_path, *plain) == list(plain)
    # Starts of long ago say nothing about these.
    starts.write_text("1000\n1001\n")
    assert hyprland_gets(tmp_path, *plain) == list(plain) and len(starts.read_text().split()) == 1
    # A restart after a crash is counted with the crashes, not with the starts.
    assert hyprland_gets(tmp_path, *plain, "--safe-mode") == list(plain) and len(starts.read_text().split()) == 1


def test_a_start_that_cannot_be_counted_is_started_as_asked(tmp_path):
    for _ in range(4):
        assert hyprland_gets(tmp_path, "--locked", runtime=False) == ["--locked"]
