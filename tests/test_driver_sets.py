"""The drivers only some computers need: how they get on the image, the check that they fit its Linux, and the one the
live stick puts in by itself.

pacman, dkms, tar and the kernel's own tools are stand-ins here: nothing is downloaded, built or loaded. What the
installer does with the sets is in test_installer.py.
"""

import io
import os
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest
from payload import ROOT

DRIVER_SETS = ROOT / "scripts/driver-sets.sh"
BUILD_ISO = ROOT / "scripts/build-iso.sh"
LIVE = ROOT / "iso/airootfs/usr/lib/bombadil-live/drivers"
KERNEL = "7.3.10-arch1-1"
LINUX = "7.3.10.arch1-1"


def program(folder: Path, name: str, body: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("#!/usr/bin/env bash\n" + body + "\n")
    (folder / name).chmod(0o755)


@pytest.mark.parametrize("script", [DRIVER_SETS, LIVE], ids=lambda p: p.name)
def test_the_scripts_parse_and_are_clean(script):
    subprocess.run(["bash", "-n", str(script)], check=True)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", "-x", str(script)], check=True)
    assert os.access(script, os.X_OK)


# -- scripts/driver-sets.sh ---------------------------------------------------------------------------------------

# What each package pulls in, itself included, for a pacman that knows nothing else.
CLOSURE = {
    "base": "glibc zlib base", "linux": "kmod linux", "mesa": "libglvnd mesa",
    "nvidia-open": "libglvnd nvidia-utils linux nvidia-open", "nvidia-utils": "libglvnd egl-gbm nvidia-utils",
    "libva-nvidia-driver": "libva libva-nvidia-driver",
    "broadcom-wl-dkms": "gcc make kmod dkms broadcom-wl-dkms", "linux-headers": "pahole linux-headers",
}
PACMAN = r"""
set -o pipefail
echo "$*" >>"$FAKE/calls"
cache=""; format=""; names=()
while (( $# )); do
  case "$1" in
    --config|--dbpath) shift ;;
    --cachedir) cache=$2; shift ;;
    --print-format) format=$2; shift ;;
    -Sy) exit "${SYNC_RC:-0}" ;;
    -S*) action=$1 ;;
    -*) ;;
    *) names+=("$1") ;;
  esac
  shift
done
if [[ "$action" == -Sp ]]; then
  [[ "$format" == '%n %f' ]] || exit 9
  for n in "${names[@]}"; do
    [[ -r "$FAKE/closure/$n" ]] || { echo "error: target not found: $n" >&2; exit 1; }
    cat "$FAKE/closure/$n"
  done | tr ' ' '\n' | awk '!seen[$0]++ { print $0, $0 "-1:2-3-x86_64.pkg.tar.zst" }'
else   # -Swdd: just these, nothing they need
  for n in "${names[@]}"; do
    [[ "$n" != "${NOT_THERE:-}" ]] || continue
    echo "$n" >"$cache/$n-1:2-3-x86_64.pkg.tar.zst"; echo sig >"$cache/$n-1:2-3-x86_64.pkg.tar.zst.sig"
  done
fi
"""


class Build:
    def __init__(self, tmp_path: Path, image: str = "# the image\nbase\nlinux   # the kernel\n\nmesa\nlibva\n"):
        self.fake, self.profile, self.cache = tmp_path / "fake", tmp_path / "profile", tmp_path / "cache"
        (self.fake / "closure").mkdir(parents=True)
        self.profile.mkdir()
        self.cache.mkdir()
        for name, needs in {**CLOSURE, "libva": "libva"}.items():
            (self.fake / "closure" / name).write_text(needs + "\n")
        (self.profile / "pacman.conf").write_text("[options]\n")
        (self.profile / "packages.x86_64").write_text(image)
        program(self.fake / "bin", "pacman", PACMAN)
        self.sets = self.profile / "airootfs/var/lib/bombadil/drivers"
        self.env = {"PATH": f"{self.fake / 'bin'}:/usr/bin:/bin", "FAKE": str(self.fake),
                    "WORK": str(tmp_path / "work"), "BOMBADIL_PKG_CACHE": str(self.cache)}

    def run(self, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(DRIVER_SETS), str(self.profile)], env={**self.env, **env},
                              capture_output=True, text=True)

    def calls(self) -> list[str]:
        return (self.fake / "calls").read_text().splitlines()

    def names(self, kind: str) -> set[str]:
        return {p.name.removesuffix("-1:2-3-x86_64.pkg.tar.zst") for p in (self.sets / kind).glob("*.pkg.tar.*")}


def test_a_set_is_what_its_drivers_need_and_the_image_does_not_have(tmp_path):
    b = Build(tmp_path)
    r = b.run()
    assert r.returncode == 0, r.stderr
    # Neither what the image names (linux, mesa) nor what that pulls in (libglvnd, kmod), and no signature files.
    assert b.names("nvidia") == {"nvidia-open", "nvidia-utils", "egl-gbm", "libva-nvidia-driver"}
    assert b.names("broadcom") == {"broadcom-wl-dkms", "dkms", "gcc", "make", "linux-headers", "pahole"}
    # What was asked for is written beside them, for the installer to tell it from what came along.
    assert (b.sets / "nvidia/packages").read_text().split() == ["nvidia-open", "nvidia-utils", "libva-nvidia-driver"]
    assert (b.sets / "broadcom/packages").read_text().split() == ["broadcom-wl-dkms", "linux-headers"]
    # The size of each is said.
    nvidia, broadcom = r.stdout.splitlines()
    assert nvidia.startswith("Driver set nvidia: 4 packages, ")
    assert broadcom.startswith("Driver set broadcom: 6 packages, ")


def test_the_sets_come_from_the_profiles_own_mirror_with_a_database_of_their_own(tmp_path):
    b = Build(tmp_path)
    assert b.run().returncode == 0
    for call in b.calls():
        assert f"--config {b.profile}/pacman.conf --dbpath {tmp_path}/work/drivers-db --cachedir {b.cache}" in call
    assert not (tmp_path / "work/drivers-db").exists()
    # The image's packages come first each time, so where two packages can fill a need, the one the image has does.
    lists = [c.split("%n %f ")[1] for c in b.calls() if " -Sp " in c]
    assert lists == ["base linux mesa libva", "base linux mesa libva nvidia-open nvidia-utils libva-nvidia-driver",
                     "base linux mesa libva broadcom-wl-dkms linux-headers"]
    # Only the set is downloaded: the image's packages are, once more, mkarchiso's.
    downloads = [c for c in b.calls() if " -Swdd " in c]
    assert len(downloads) == 2 and all(" linux " not in f"{c} " and "mesa" not in c for c in downloads)


def test_everybody_on_the_image_can_read_the_sets(tmp_path):
    b = Build(tmp_path)
    r = subprocess.run(["bash", "-c", f'umask 077; bash "{DRIVER_SETS}" "{b.profile}"'], env=b.env)
    assert r.returncode == 0
    for p in [b.sets, *b.sets.rglob("*"), b.sets.parent, b.sets.parent.parent, b.sets.parent.parent.parent]:
        assert p.stat().st_mode & 0o777 == (0o755 if p.is_dir() else 0o644), p


def test_a_build_can_leave_the_sets_out(tmp_path):
    b = Build(tmp_path)
    b.run()
    (b.fake / "calls").write_text("")
    r = b.run(BOMBADIL_NO_DRIVERS="1")
    assert r.returncode == 0 and "no driver sets" in r.stdout and b.calls() == []
    assert not b.sets.exists()   # one of an earlier build does not stay either


@pytest.mark.parametrize("env,words", [
    ({"SYNC_RC": "1"}, "package lists could not be downloaded"),
    ({"NOT_THERE": "gcc"}, "pacman downloaded no gcc-1:2-3-x86_64.pkg.tar.zst"),
])
def test_a_set_that_is_not_whole_fails_the_build(tmp_path, env, words):
    r = Build(tmp_path).run(**env)
    assert r.returncode == 1 and words in r.stderr


def test_a_driver_that_is_in_the_image_itself_fails_the_build(tmp_path):
    # It would be on every computer, and switch nouveau off there.
    b = Build(tmp_path, image="base\nlinux\nnvidia-utils\n")
    r = b.run()
    assert r.returncode == 1 and "nvidia-utils is in the image's own packages" in r.stderr
    b = Build(tmp_path / "b", image="base\nno-such-package\n")
    r = b.run()
    assert r.returncode == 1 and "cannot work out what the image's own packages pull in" in r.stderr


def test_an_unwritable_package_cache_is_not_used(tmp_path):
    b = Build(tmp_path)
    assert b.run(BOMBADIL_PKG_CACHE=str(tmp_path / "none")).returncode == 0
    assert b.names("nvidia") and (tmp_path / "work/drivers-cache").is_dir()


# -- the check in scripts/build-iso.sh ------------------------------------------------------------------------------

def test_the_image_build_packs_the_sets_just_before_the_image_and_checks_them_after():
    text = BUILD_ISO.read_text()
    pack = text.index('WORK="$work" "$root/scripts/driver-sets.sh" "$profile"')
    # After the profile has its final pacman.conf and list of packages, which is what a set is worked out against.
    assert text.index('echo "$pkg" >> "$profile/packages.x86_64"') < pack < text.index("mkarchiso -v")
    assert text.index("mkarchiso -v") < text.index("\nverify_drivers\n") < text.index("\nverify_image\n")
    # What is downloaded comes after the packages are signed and checked, never between the key and what it signs.
    assert text.index('"$root/scripts/build-package.sh" "$work/repo"') < pack


def package(path: Path, *names: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w") as tar:
        for n in (".PKGINFO", *names):
            tar.addfile(tarfile.TarInfo(n), io.BytesIO(b""))


class Image:
    """The tree mkarchiso leaves, as far as verify_drivers looks."""

    def __init__(self, tmp_path: Path, *, kernel: str = KERNEL, linux: str = LINUX, headers: str = LINUX,
                 module_for: str = KERNEL):
        self.work, self.bin = tmp_path / "work", tmp_path / "bin"
        self.root = self.work / "build/x86_64/airootfs"
        for f in (f"usr/lib/modules/{kernel}/vmlinuz", f"var/lib/pacman/local/linux-{linux}/desc",
                  "var/lib/pacman/local/linux-api-headers-7.2-1/desc", "var/lib/pacman/local/linux-firmware-1-1/desc"):
            (self.root / f).parent.mkdir(parents=True, exist_ok=True)
            (self.root / f).write_text("x")
        self.sets = self.root / "var/lib/bombadil/drivers"
        package(self.sets / "nvidia/nvidia-open-620.85.02-6-x86_64.pkg.tar.zst",
                "usr/lib/modules/", f"usr/lib/modules/{module_for}/extramodules/nvidia-drm.ko.zst",
                f"usr/lib/modules/{module_for}/extramodules/nvidia.ko.zst")
        package(self.sets / "nvidia/egl-wayland-4:1.1.24-1-x86_64.pkg.tar.zst")
        package(self.sets / f"broadcom/linux-headers-{headers}-x86_64.pkg.tar.zst")
        program(self.bin, "pacman", f'echo "$*" >>"{tmp_path}/calls"\n'
                '[[ "$*" != *"/${INCOMPLETE:-none}/"* ]] || { echo "unable to satisfy dependency" >&2; exit 1; }')
        self.calls = tmp_path / "calls"

    def verify(self, **env: str) -> subprocess.CompletedProcess:
        text = BUILD_ISO.read_text()
        start = text.index("verify_drivers() {")
        function = text[start:text.index("\n}\n", start) + 3]
        return subprocess.run(["bash", "-c", f'set -euo pipefail\nwork="$1"\n{function}\nverify_drivers', "_",
                               str(self.work)], env={"PATH": f"{self.bin}:/usr/bin:/bin", **env},
                              capture_output=True, text=True)


AGAIN = "The package mirror changed while the image was being built: build it again."


def test_sets_that_fit_the_images_linux_pass_and_their_size_is_said(tmp_path):
    i = Image(tmp_path)
    r = i.verify()
    assert r.returncode == 0, r.stderr
    said = r.stdout.splitlines()
    assert [ln.split(":")[0] for ln in said] == ["Driver set nvidia", "Driver set broadcom"]
    assert all(ln.endswith(f"on the image, for Linux {KERNEL}") for ln in said)
    # pacman is asked with the image's own list of packages, and only to print: nothing is installed.
    calls = i.calls.read_text().splitlines()
    assert len(calls) == 2
    assert all(f"--dbpath {i.root}/var/lib/pacman" in c and "-U --print-format" in c for c in calls)


@pytest.mark.parametrize("change,words", [
    ({"module_for": "7.3.11-arch1-1"}, f"NVIDIA's driver is for Linux 7.3.11-arch1-1, and the image has {KERNEL}"),
    ({"headers": "7.3.11.arch1-1"}, f"the headers are for Linux 7.3.11.arch1-1, and the image has {LINUX}"),
    ({"headers": "7.3.10.arch1-2"}, f"the headers are for Linux 7.3.10.arch1-2, and the image has {LINUX}"),
])
def test_a_mirror_that_moved_during_the_build_fails_it_and_says_to_build_again(tmp_path, change, words):
    r = Image(tmp_path, **change).verify()
    assert r.returncode == 1 and words in r.stderr and AGAIN in r.stderr


def test_a_set_that_would_not_install_offline_fails_the_build(tmp_path):
    r = Image(tmp_path).verify(INCOMPLETE="broadcom")
    assert r.returncode == 1 and AGAIN in r.stderr
    assert "the broadcom drivers do not fit the packages in the image" in r.stderr


def test_an_image_without_a_set_fails_the_build_unless_that_was_asked_for(tmp_path):
    i = Image(tmp_path)
    shutil.rmtree(i.sets / "nvidia")
    r = i.verify()
    assert r.returncode == 1 and "the image has no nvidia driver set" in r.stderr
    r = i.verify(BOMBADIL_NO_DRIVERS="1")
    assert r.returncode == 0 and "installs without NVIDIA's driver" in r.stdout


def test_an_image_with_two_kernels_is_not_checked_against_one_of_them(tmp_path):
    i = Image(tmp_path)
    (i.root / "usr/lib/modules/7.3.9-arch1-1").mkdir()
    (i.root / "usr/lib/modules/7.3.9-arch1-1/vmlinuz").write_text("x")
    r = i.verify()
    assert r.returncode == 1 and "does not have one kernel" in r.stderr


# -- the live stick: Broadcom's Wi-Fi driver ------------------------------------------------------------------------

class Stick:
    """A live system in a folder. Its commands write down what they were asked, and do as much of it as a test needs."""

    def __init__(self, tmp_path: Path, *, vendor: str = "0x14e4", cls: str = "0x028000", needs: bool = True):
        self.root, self.bin, self.log = tmp_path / "live", tmp_path / "bin", tmp_path / "calls"
        self.device = self.root / "sys/bus/pci/devices/0000:03:00.0"
        self.device.mkdir(parents=True)
        (self.device / "vendor").write_text(vendor + "\n")
        (self.device / "class").write_text(cls + "\n")
        files = self.root / "var/lib/bombadil/drivers/broadcom"
        files.mkdir(parents=True)
        for f in ("broadcom-wl-dkms-1.pkg.tar.zst", "gcc-1.pkg.tar.zst", "gcc-1.pkg.tar.zst.sig"):
            (files / f).write_text("x")
        (self.root / "run/archiso/airootfs").mkdir(parents=True)
        self.modules = self.root / f"usr/lib/modules/{KERNEL}"
        self.modules.mkdir(parents=True)
        self.log.write_text("")
        note = 'echo "${0##*/} $*" >>"$LOG"\n'
        program(self.bin, "uname", f"echo {KERNEL}")
        program(self.bin, "python3", note + (r"printf 'broadcom\tBCM4360\tBroadcom driver\n'" if needs else ""))
        for name in ("mount", "umount", "depmod", "udevadm"):
            program(self.bin, name, note)
        program(self.bin, "mountpoint", "exit 0")
        # The packages, unpacked in the copy: only what the script reads from them.
        program(self.bin, "tar", note + 'mkdir -p "$2/usr/lib/modprobe.d"\n'
                'printf "# off\\nblacklist b43\\nblacklist bcma\\n" >"$2/usr/lib/modprobe.d/broadcom-wl-dkms.conf"')
        program(self.bin, "arch-chroot", note + '[[ "${BUILD:-ok}" == ok ]] || { echo "no headers"; exit 1; }\n'
                f'd="$1/usr/lib/modules/{KERNEL}/updates/dkms"; mkdir -p "$d"; echo module >"$d/wl.ko.zst"')
        program(self.bin, "sleep", "")
        program(self.bin, "modprobe", note + f'''
case "$*" in
  wl) [[ "${{CHIP:-ok}}" != ok ]] || ln -sfn ../../drivers/wl "{self.device}/driver" ;;
esac''')

    def start(self, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(LIVE)], capture_output=True, text=True, timeout=60, env={
            "PATH": f"{self.bin}:/usr/bin:/bin", "LOG": str(self.log), "BOMBADIL_ROOT": str(self.root),
            "BOMBADIL_SYS": str(self.root / "sys"), **env})

    def calls(self, name: str = "") -> list[str]:
        return [ln for ln in self.log.read_text().splitlines() if ln.startswith(name)]

    def blacklist(self) -> Path:
        return self.root / "run/modprobe.d/bombadil-broadcom.conf"


@pytest.mark.parametrize("hardware", [{"vendor": "0x8086"}, {"cls": "0x020000"}])
def test_a_computer_without_a_broadcom_wifi_chip_loses_no_time_to_it(tmp_path, hardware):
    # Not even Python starts: this runs on every start of the stick.
    s = Stick(tmp_path, **hardware)
    r = s.start()
    assert (r.returncode, r.stdout, r.stderr, s.calls()) == (0, "", "", [])


def test_a_broadcom_chip_that_linux_drives_by_itself_is_left_alone(tmp_path):
    s = Stick(tmp_path, needs=False)
    r = s.start()
    assert (r.returncode, r.stdout) == (0, "")
    # Asked once the drivers Linux has are up: before that, no chip has an interface yet.
    assert s.calls() == ["udevadm settle --timeout=30", "python3 -m bombadil.hardware --drivers"]


def test_the_chips_driver_is_built_in_a_copy_and_only_the_module_reaches_the_live_system(tmp_path):
    s = Stick(tmp_path)
    r = s.start()
    assert r.returncode == 0 and "Broadcom's Wi-Fi driver is in" in r.stdout, r.stdout + r.stderr
    assert (s.modules / "updates/wl.ko.zst").read_text() == "module\n"
    # The drivers that would take the chip are off, in /run: this session only.
    assert s.blacklist().read_text() == "blacklist b43\nblacklist bcma\n"
    # Each package was unpacked over the copy, and the signature file was not taken for one. No hook ran.
    unpacked = s.calls("tar")
    assert len(unpacked) == 2 and all(f"-C {s.root}/run/bombadil-live-drivers/new" in c for c in unpacked)
    built = s.calls("arch-chroot")
    assert len(built) == 1 and "dkms install" in built[0] and built[0].endswith(f"_ {KERNEL}")
    # First the new module is known and the others are out, then it is loaded.
    order = [c for c in s.calls() if c.startswith(("depmod", "modprobe"))]
    assert order[0] == f"depmod {KERNEL}" and order[-1] == "modprobe wl"
    assert {"modprobe -r b43", "modprobe -r bcma"} <= set(order[1:-1])
    # The copy goes away again.
    assert s.calls("umount")[-1].endswith("/run/bombadil-live-drivers")


def test_a_driver_that_does_not_build_changes_nothing(tmp_path):
    s = Stick(tmp_path)
    r = s.start(BUILD="no")
    assert r.returncode == 1 and "could not be built" in r.stdout and "phone's USB network" in r.stdout
    assert "no headers" in (s.root / "run/bombadil-live-drivers.log").read_text()
    assert not (s.modules / "updates").exists() and not s.blacklist().exists()
    assert s.calls("modprobe") == [] and s.calls("umount")


def test_a_driver_the_chip_does_not_work_with_is_taken_out_and_linux_gets_the_chip_back(tmp_path):
    s = Stick(tmp_path)
    r = s.start(CHIP="no")
    assert r.returncode == 1 and "the chip does not work with it" in r.stdout
    assert list((s.modules / "updates").iterdir()) == [] and not s.blacklist().exists()
    assert "modprobe -r wl" in s.calls() and "--action=add" in s.calls("udevadm")[-1]
    # In that order: the drivers are not asked back while the blacklist is still there.
    assert s.calls().index("modprobe -r wl") < s.calls().index(s.calls("udevadm")[-1])


def test_nothing_is_built_where_the_live_image_is_not(tmp_path):
    s = Stick(tmp_path)
    shutil.rmtree(s.root / "run/archiso")
    r = s.start()
    assert r.returncode == 0 and "not the live stick" in r.stdout and s.calls("mount") == []


def test_the_live_stick_never_takes_nvidias_driver():
    # Its screen is running on nouveau.
    code = [ln for ln in LIVE.read_text().splitlines() if not ln.lstrip().startswith("#")]
    assert "nvidia" not in "\n".join(code).lower()
