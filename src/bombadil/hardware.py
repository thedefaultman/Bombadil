"""What this computer is made of, and what works on it.

    python3 -m bombadil.hardware             the parts, a line each, for a person
    python3 -m bombadil.hardware --json      the same, for a program
    python3 -m bombadil.hardware --drivers   the driver sets this computer needs, for the installer and the live stick

It reads /sys and asks no model and no network. A part is a row: its name in plain words, a state (works, limited,
needs, missing) and one plain sentence. "needs" is the state somebody can do something about: a driver that exists and
is not here. The rows are what the kernel shows at this moment, so "works" means a driver has the device and shows it
to programs. It does not mean anybody has heard the speakers.

What it cannot see it does not guess at. A laptop with no fingerprint reader has no row for one, and a class that is not
in /sys at all (its module is not loaded, or the tree is a test's) is no proof that anything is broken. Wi-Fi is the
exception: a laptop where none can be seen has a row that says so.

NVIDIA: nvidia-open drives Turing (PCI device 0x1e00) and newer. Older cards stay on nouveau. The live stick is always
on nouveau, so there a newer card "gets NVIDIA's open driver when you install".

Broadcom: most of its Wi-Fi chips work with drivers that are in Linux (brcmsmac and brcmfmac) and are left alone. The
ones in WL work only with Broadcom's own `wl`: b43, the driver in Linux that knows some of them, wants firmware that
nobody may hand out. A chip b43 or brcmsmac can drive sits behind a bus bridge (ssb, bcma) that Linux binds first, so
a bound driver there proves nothing: only a Wi-Fi interface does.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass, field
from pathlib import Path

WORKS, LIMITED, NEEDS, MISSING = "works", "limited", "needs", "missing"
# What a picture and a sentence speak of first: what can be fixed now, then what is broken, then what is only slower.
ORDER = (NEEDS, MISSING, LIMITED)
# The parts, in the order they are shown, as the short names of a list.
KEYS = {"graphics": "graphics", "wifi": "Wi-Fi", "bluetooth": "Bluetooth", "sound": "sound", "brightness": "brightness",
        "touchpad": "touchpad", "battery": "battery", "wired": "wired network", "camera": "camera",
        "fingerprint": "fingerprint reader", "disk": "disk"}

TURING = 0x1E00
WHAT = {"nvidia": "NVIDIA's open driver", "broadcom": "Broadcom's own Wi-Fi driver"}
UNNAMED = {"nvidia": "NVIDIA graphics", "broadcom": "Broadcom Wi-Fi"}

# Broadcom's Wi-Fi chips that need `wl`, by PCI device id (it is in `wl`'s own table, and no driver in Linux runs it
# with firmware Linux carries).
WL = {0x4311: "BCM4311", 0x4312: "BCM4311", 0x4313: "BCM4311", 0x4315: "BCM4312", 0x4328: "BCM4321", 0x4329: "BCM4321",
      0x432A: "BCM4321", 0x432B: "BCM4322", 0x432C: "BCM4322", 0x432D: "BCM4322", 0x4331: "BCM4331", 0x4350: "BCM43222",
      0x4351: "BCM43222", 0x4358: "BCM43227", 0x4359: "BCM43228", 0x4360: "BCM4360", 0x4365: "BCM43142",
      0x43A0: "BCM4360", 0x43A1: "BCM4360", 0x43A2: "BCM4360", 0x43A9: "BCM43217", 0x43AA: "BCM43131",
      0x43AE: "BCM43162", 0x43B1: "BCM4352", 0x43B2: "BCM4352", 0x43B3: "BCM4352"}
# (The one id two chips share: with Broadcom's own subsystem it is a BCM4366, which brcmfmac drives.)
WL_NOT = {(0x4365, 0x14E4, 0x4365)}
BRIDGES = {"b43-pci-bridge", "bcma-pci-bridge"}

INTEL, AMD, ATI, NVIDIA, BROADCOM = 0x8086, 0x1022, 0x1002, 0x10DE, 0x14E4
VENDORS = {INTEL: "Intel", AMD: "AMD", ATI: "AMD", NVIDIA: "NVIDIA", BROADCOM: "Broadcom", 0x14C3: "MediaTek",
           0x10EC: "Realtek", 0x0BDA: "Realtek", 0x168C: "Qualcomm", 0x17CB: "Qualcomm", 0x0CF3: "Qualcomm",
           0x1969: "Qualcomm", 0x11AB: "Marvell", 0x1B4B: "Marvell", 0x1AF4: "Virtio", 0x1A03: "ASPEED",
           0x102B: "Matrox", 0x8087: "Intel", 0x0A5C: "Broadcom", 0x0E8D: "MediaTek", 0x05AC: "Apple", 0x106B: "Apple",
           0x27C6: "Goodix", 0x04F3: "Elan", 0x06CB: "Synaptics", 0x138A: "Validity", 0x1C7A: "Egis",
           0x10A5: "FPC", 0x2808: "FocalTech", 0x08FF: "AuthenTec", 0x147E: "Upek"}
VIRTUAL_GPUS = {0x1234, 0x1AF4, 0x1B36, 0x15AD, 0x80EE, 0x1414}   # QEMU, virtio, QXL, VMware, VirtualBox, Hyper-V
_VIRTUAL = re.compile(r"qemu|kvm|vmware|virtualbox|innotek|virtual machine|parallels|bochs|xen|bhyve|compute engine",
                      re.IGNORECASE)
PORTABLE = {"8", "9", "10", "11", "14", "30", "31", "32"}         # SMBIOS chassis types: laptops, tablets, convertibles
WITH_TOUCHPAD = {"8", "9", "10", "14", "31"}                      # the ones of those that have a keyboard fixed to them
FINGERPRINT = {0x27C6, 0x04F3, 0x06CB, 0x138A, 0x1C7A, 0x10A5, 0x2808, 0x08FF, 0x147E}
# Laptop cameras that are on the PCI bus and not on USB. Linux has a driver for the first kind, but only for the image
# processor: a program gets no picture from it by itself. It has none for the second, in Apple's older laptops.
_IPU = (0x9D32, 0x462E, 0x465D, 0x4E19, 0x7D19, 0x9A19, 0xA75D, 0x645D, 0xB05D)
PCI_CAMERAS = {**{(INTEL, d): "Camera on Intel's image chip" for d in _IPU}, (BROADCOM, 0x1570): "FaceTime HD camera"}

NAME_WAIT = 0.15   # seconds for the names. A name is worth less than an answer in time, so then it is vendor and id
UNREAD = "I could not read what is in this computer."
LONGEST = 160      # what the line over a picture holds (cards.MAX_SAY)
OTHER_WIFI = "so use a USB Wi-Fi adapter or your phone's USB sharing"


@dataclass
class Row:
    key: str                    # one of KEYS
    name: str                   # the device in plain words: "Intel Wi-Fi 6 AX200"
    state: str                  # works, limited, needs, missing
    text: str = ""              # one plain sentence; from `does` when there is nothing more to say
    does: str = "works"         # the same for the middle of one: "The Wi-Fi <does>.", "..., which <does>."
    noun: str = ""              # what a sentence calls it: "Wi-Fi", "GeForce RTX 3060"
    note: str = ""              # a few words of it, for a box of the picture (cards.MAX_SUB); from `does` too
    driver: str = ""            # the driver set that would help, when it is missing
    order: int = field(default=0, repr=False)

    def __post_init__(self):
        self.name = plain(self.name)
        self.noun = self.noun or KEYS[self.key]
        short = self.does.removeprefix("is ")
        short = short[:1].upper() + short[1:]
        self.text, self.note = self.text or f"{short}.", self.note or short
        self.order = list(KEYS).index(self.key)

    def public(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k in ("key", "name", "state", "text")}


def plain(text: str | None) -> str:
    """A name a device gave, safe to print on a terminal and to split on tabs (as installplan._plain): a USB device can
    say anything it likes about itself."""
    return " ".join("".join(c if c.isprintable() else " " for c in (text or "")).split())


# ------------------------------------------------------------------------------------------------- reading /sys

def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def _hex(path: Path) -> int:
    try:
        return int(_read(path) or "0", 16)
    except ValueError:
        return 0


def _list(path: Path) -> list[Path]:
    try:
        return sorted(path.iterdir())
    except OSError:
        return []


def _driver(dev: Path) -> str:
    link = dev / "driver"
    return os.path.basename(os.path.realpath(link)) if link.is_symlink() or link.exists() else ""


@dataclass
class Device:
    path: Path                  # where it really is, so that what hangs beneath it can be told by its path
    vendor: int
    device: int
    cls: int = 0                # PCI: class and subclass (0x0280); USB: the device class
    driver: str = ""
    product: str = ""           # USB: what it calls itself
    sub: tuple[int, int] = (0, 0)   # PCI: the maker of the board, and its number for it
    bus: str = "pci"
    faces: list[tuple[int, int, int, str]] = field(default_factory=list)   # USB: class, sub, protocol, driver of each

    @property
    def modalias(self) -> str:
        if self.bus == "usb":
            return f"usb:v{self.vendor:04X}p{self.device:04X}"
        return f"pci:v{self.vendor:08X}d{self.device:08X}"

    def holds(self, other: Path) -> bool:
        """Is `other` this device, or something beneath it?"""
        return other == self.path or self.path in other.parents


class Machine:
    """What /sys shows, read once. `root` is /sys or a tree in its shape (BOMBADIL_SYS, for the tests); beside such a
    tree `proc` and `run` may stand for /proc and /run."""

    def __init__(self, root: str | Path | None = None, live: bool | None = None):
        given = root or os.environ.get("BOMBADIL_SYS")
        self.sys = Path(given or "/sys")
        beside = self.sys.parent if given else Path("/")
        self.proc, self.run = beside / "proc", beside / "run"
        self.live = (self.run / "archiso").exists() if live is None else live
        self.safe_graphics = "nomodeset" in _read(self.proc / "cmdline").split()
        self.pci = [d for p in _list(self.sys / "bus/pci/devices") if (d := self._pci(p))]
        self.usb = self._usb(_list(self.sys / "bus/usb/devices"))
        dmi = self.sys / "class/dmi/id"
        self.chassis = _read(dmi / "chassis_type")
        # (A mouse's battery says its scope is that device.)
        self.batteries = [p for p in self.members("power_supply") if _read(p / "type") == "Battery"
                          and _read(p / "scope") != "Device" and _read(p / "present") != "0"]
        self.laptop = self.chassis in PORTABLE or bool(self.batteries)
        maker, version, product = (plain(_read(dmi / n)) for n in ("sys_vendor", "product_version", "product_name"))
        self.virtual = bool(_VIRTUAL.search(f"{maker} {product}")) or any(
            d.cls >> 8 == 3 and d.vendor in VIRTUAL_GPUS for d in self.pci)
        self.model = "" if self.virtual else _model(maker, version, product)

    def has(self, cls: str) -> bool:
        return (self.sys / "class" / cls).is_dir()

    def members(self, cls: str) -> list[Path]:
        return _list(self.sys / "class" / cls)

    def _pci(self, p: Path) -> Device | None:
        cls = _hex(p / "class") >> 8
        if cls >> 8 not in (0x01, 0x02, 0x03, 0x04):   # storage, network, graphics, sound and cameras
            return None
        return Device(p.resolve(), _hex(p / "vendor"), _hex(p / "device"), cls, _driver(p),
                      sub=(_hex(p / "subsystem_vendor"), _hex(p / "subsystem_device")))

    @staticmethod
    def _usb(listed: list[Path]) -> list[Device]:
        out = []
        for p in listed:
            if ":" in p.name or not (p / "idVendor").exists():
                continue
            dev = Device(p.resolve(), _hex(p / "idVendor"), _hex(p / "idProduct"), _hex(p / "bDeviceClass"),
                         product=plain(_read(p / "product")), bus="usb")
            # "1-4:1.0" is an interface of "1-4". (A hub's are only about being a hub.)
            dev.faces = [(_hex(i / "bInterfaceClass"), _hex(i / "bInterfaceSubClass"), _hex(i / "bInterfaceProtocol"),
                          _driver(i)) for i in listed if i.name.startswith(p.name + ":")]
            out.append(dev)
        return out

    def usb_of(self, path: Path) -> Device | None:
        """The USB device this hangs on, and not the hub that one is plugged into."""
        return max((u for u in self.usb if u.holds(path)), key=lambda u: len(u.path.parts), default=None)

    def switched_off(self, kind: str) -> str:
        """"hard": a key or a switch on the laptop holds this radio off; "soft": a program does; "" when it is on."""
        found = ""
        for r in self.members("rfkill"):
            if _read(r / "type") == kind:
                if _read(r / "hard") == "1":
                    return "hard"
                found = found or ("soft" if _read(r / "soft") == "1" else "")
        return found


_JUNK = re.compile(r"to be filled|default string|system product|system version|not specified|not applicable|^none$|"
                   r"^o\.?e\.?m|unknown|^[0-9a-z]{10}$|^rev\b|^[\d.]+$", re.IGNORECASE)


def _model(maker: str, version: str, product: str) -> str:
    """What the maker calls the computer: "ThinkPad T480", "MacBookPro11,4"; "" when it is a placeholder."""
    # Lenovo writes the name people know in the version, everybody else in the product name.
    names = (version, product) if maker.upper() == "LENOVO" else (product,)
    name = next((n for n in names if n and not _JUNK.search(n)), "")
    name = name.partition("_")[0]       # ASUS writes the board after the name: "ROG Zephyrus G14 GA402XI_GA402XI"
    return name if len(name) <= 40 else ""


# ------------------------------------------------------------------------------------------------- names

_KNOWN: dict[str, str] = {}   # what the database said, for as long as this process lives: it does not change


def database(modaliases: list[str], within: float = NAME_WAIT) -> dict[str, str]:
    """The names udev's hardware database has for these, asked side by side and never waited for past `within`. One that
    did not answer is not remembered, so the next question asks again."""
    ask = [m for m in dict.fromkeys(modaliases) if m not in _KNOWN]
    if ask:
        pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="hardware")
        jobs = {m: pool.submit(_query, m, max(within, 1.0)) for m in ask}
        wait(jobs.values(), timeout=within)
        for m, job in jobs.items():
            if job.done() and job.result() is not None:
                _KNOWN[m] = job.result()
        pool.shutdown(wait=False, cancel_futures=True)
    return {m: _KNOWN[m] for m in modaliases if _KNOWN.get(m)}


def _query(modalias: str, timeout: float) -> str | None:
    try:
        r = subprocess.run(["systemd-hwdb", "query", modalias], capture_output=True, text=True, errors="replace",
                           timeout=timeout, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return next((line.partition("=")[2] for line in r.stdout.splitlines()
                 if line.startswith("ID_MODEL_FROM_DATABASE=")), "") if r.returncode == 0 else None


_MAKERS = re.compile(r"\b(corporation|corp|incorporated|inc|co|ltd|limited|semiconductor|technologies|technology)\b"
                     r"\.?,?", re.IGNORECASE)


def _raw(dev: Device) -> str:
    vendor = VENDORS.get(dev.vendor)
    return f"{vendor} {dev.device:04x}" if vendor else f"{dev.vendor:04x}:{dev.device:04x}"


def _with_vendor(name: str, dev: Device) -> str:
    vendor = VENDORS.get(dev.vendor, "")
    if not vendor or vendor.lower() in name.lower() or name.startswith("GeForce"):
        return name
    return f"{vendor} {name}"


def graphics_name(model: str, dev: Device) -> str:
    """"GA106M [GeForce RTX 3060 Mobile / Max-Q]" -> "GeForce RTX 3060": the name on the box, without the chip's own."""
    model = plain(model)
    if not model:
        return _raw(dev)
    named = re.search(r"\[([^\]]+)\]", model)
    text = re.sub(r"\(.*?\)|\b(mobile|max-q|(integrated )?graphics controller)\b", "",
                  named.group(1) if named else model, flags=re.IGNORECASE)
    kinds = list(dict.fromkeys(" ".join(p.split()) for p in text.split("/") if p.strip()))
    name = (kinds[0] if kinds else model) if len(kinds) < 2 else "/".join(kinds)
    if len(kinds) > 1 and len(name) > 24:
        name = f"{kinds[0]} series"     # one id for a whole row of cards, and they are not told apart here
    if not named and dev.vendor in (INTEL, ATI):    # "Phoenix1", "Haswell-ULT ...": the chip's name in the factory
        return "Intel graphics" if dev.vendor == INTEL else "AMD Radeon graphics"
    return _with_vendor(name, dev)


def wifi_name(model: str, dev: Device) -> str:
    """"MT7922 802.11ax PCI Express Wireless Network Adapter" -> "MediaTek MT7922"."""
    if _needs_wl(dev):
        return f"Broadcom {WL[dev.device]}"
    model = plain(model)
    if not model:
        return _raw(dev)
    if "CNVi" in model:                                   # "Alder Lake-P PCH CNVi WiFi": the radio in Intel's own chip
        return _with_vendor("Wi-Fi", dev)
    text = re.sub(r"\[.*?\]|\(.*?\)", "", model)
    text = re.sub(r"\b802\.11\S*|\bPCI[ -]?Express\b|\bPCIe\b|\bWireless (LAN |Network )?(Adapter|Controller)\b|"
                  r"\bNetwork Adapter\b|\bDual Band\b|\b\d+MHz\b|\b\dx\d\b", "", text, flags=re.IGNORECASE)
    return _with_vendor(" ".join(text.split()) or model, dev)


def part_name(model: str, dev: Device) -> str:
    """Any other device's: without brackets and the words about how it is plugged in."""
    model = plain(model)
    if not model:
        return dev.product and _with_vendor(_MAKERS.sub("", dev.product).strip(" ,"), dev) or _raw(dev)
    text = re.sub(r"\[.*?\]|\(.*?\)|\bPCI[ -]?Express\b|\bPCIe\b|\bController\b", "", model, flags=re.IGNORECASE)
    text = re.sub(r"^RTL8111/\S+", "RTL8111", " ".join(text.split()))
    return _with_vendor(text or model, dev)


# ------------------------------------------------------------------------------------------------- the parts

def _gpus(m: Machine) -> list[Device]:
    return [d for d in m.pci if d.cls >> 8 == 3]


def _wifi_devices(m: Machine) -> list[Device]:
    return [d for d in m.pci if d.cls == 0x0280]


def _wired_devices(m: Machine) -> list[Device]:
    return [d for d in m.pci if d.cls == 0x0200]


def _bluetooth_devices(m: Machine) -> list[Device]:
    return [d for d in m.usb if (0xE0, 1, 1) in {f[:3] for f in d.faces} or d.cls == 0xE0]


def named_devices(m: Machine) -> list[Device]:
    """The ones whose name is worth asking the database for; the others say their own in /sys."""
    return [*_gpus(m), *_wifi_devices(m), *_wired_devices(m), *_bluetooth_devices(m)]


def _open_nvidia(d: Device) -> bool:
    return d.vendor == NVIDIA and d.device >= TURING


def _graphics(m: Machine, names: dict[str, str]) -> list[Row]:
    gpus = _gpus(m)
    if not gpus:
        return []
    boot = next((d for d in gpus if _read(d.path / "boot_vga") == "1"), None)
    main = boot or next((d for d in gpus if d.vendor != NVIDIA), gpus[0])
    # The desktop's chip first: it is what "the graphics" means.
    return [_gpu(m, d, main, names.get(d.modalias, "")) for d in sorted(gpus, key=lambda d: d is not main)]


def _gpu(m: Machine, d: Device, main: Device, model: str) -> Row:
    if d.vendor in VIRTUAL_GPUS:
        return Row("graphics", "Virtual screen", WORKS,
                   "This is a virtual machine, so the computer it runs on draws the screen.", noun="graphics chip")
    name, nvidia = graphics_name(model, d), d.vendor == NVIDIA

    def row(state: str, does: str, text: str = "", **kw) -> Row:
        if d is not main:   # a laptop with two: say which one the desktop is on
            said, other = text or f"{does}.", VENDORS.get(main.vendor, "other")
            text = f"The desktop runs on the {other} chip, and this one {said[:1].lower()}{said[1:]}"
        return Row("graphics", name, state, text, does, name if nvidia else "graphics chip", **kw)

    if d.driver == "nvidia":
        return row(WORKS, "works with NVIDIA's own driver")
    if _open_nvidia(d) and m.live:
        # Before the word about safe graphics: what they get is what somebody who had to start that way wants to know.
        return row(NEEDS, "gets NVIDIA's open driver when you install", driver="nvidia")
    if m.safe_graphics:
        return Row("graphics", name, LIMITED, "This is safe graphics: it runs without its own driver, so it is slower.",
                   "runs in safe graphics, so it is slower", name if nvidia else "graphics chip")
    if _open_nvidia(d):
        return row(NEEDS, "needs NVIDIA's open driver: say “install the NVIDIA driver”", driver="nvidia",
                   note="Say “install the NVIDIA driver”")
    if not d.driver:
        return row(LIMITED, "runs without its own driver, so it is slow")
    if nvidia:
        return row(LIMITED, "runs at a low speed with the open driver", "Works with the open driver, at a low speed.")
    return row(WORKS, "works with Linux's own driver")


def _needs_wl(d: Device) -> bool:
    return d.vendor == BROADCOM and d.device in WL and (d.device, *d.sub) not in WL_NOT


def _wifi_faces(m: Machine) -> list[Path]:
    """Where each Wi-Fi interface hangs (the real folder of its device)."""
    return [(n / "device").resolve() for n in m.members("net")
            if ((n / "wireless").exists() or (n / "phy80211").exists()) and (n / "device").exists()]


def _alive(m: Machine, d: Device, faces: list[Path]) -> bool | None:
    """Does this chip have a Wi-Fi interface? None: it has a driver, and /sys has no list of interfaces to look in."""
    if any(d.holds(f) for f in faces):
        return True
    if not d.driver or d.driver in BRIDGES or m.has("net"):
        return False
    return None


def needs_broadcom(m: Machine) -> list[Device]:
    """The chips Broadcom's own driver is for. One that `wl` runs already still needs it: the live stick builds it for
    itself, and the installed system has to get it too. One that another driver runs does not."""
    faces = _wifi_faces(m)
    return [d for d in _wifi_devices(m) if _needs_wl(d) and not (d.driver != "wl" and _alive(m, d, faces))]


def _wifi(m: Machine, names: dict[str, str]) -> list[Row]:
    faces, off, rows = _wifi_faces(m), m.switched_off("wlan"), []
    chips = _wifi_devices(m)
    for d in chips:
        name, alive = wifi_name(names.get(d.modalias, ""), d), _alive(m, d, faces)
        if alive or (alive is None and d.driver):
            rows.append(_radio("wifi", name, off, "works with Broadcom's own driver" if d.driver == "wl" else "works"))
        elif _needs_wl(d):
            rows.append(_wl_row(m, name))
        elif d.driver and d.driver not in BRIDGES:
            rows.append(Row("wifi", name, LIMITED, does="did not start properly, so restart and look again"))
        elif d.vendor == BROADCOM:
            # A driver knows it and cannot run it: a BCM4318, or the chip of a Mac with Apple's T2.
            rows.append(Row("wifi", name, MISSING, does=f"needs firmware Linux does not carry, {OTHER_WIFI}",
                            note="No firmware on Linux. A USB Wi-Fi adapter works"))
        else:
            rows.append(Row("wifi", name, MISSING, does=f"has no driver on Linux yet, {OTHER_WIFI}",
                            note="No driver on Linux yet. A USB Wi-Fi adapter works"))
    for f in faces:   # an adapter in a USB port, or a chip that is on neither bus
        if not any(d.holds(f) for d in chips):
            usb = m.usb_of(f)
            name = part_name("", usb) if usb else "Wi-Fi"
            rows.append(_radio("wifi", name, off, "works, from the USB port" if usb else "works"))
    if not rows and m.laptop and not m.virtual and m.has("net"):
        # The one thing that is said although nothing shows it: a laptop has Wi-Fi, so "everything works" would not be
        # true. It is switched off in the computer's setup screen, or on a bus where a chip without a driver has no name.
        rows.append(_radio("wifi", "Wi-Fi", off) if off else
                    Row("wifi", "Wi-Fi", MISSING, does=f"was not found, {OTHER_WIFI}",
                        note="Not found. A USB Wi-Fi adapter works"))
    return rows


def _wl_row(m: Machine, name: str) -> Row:
    if (m.run / "bombadil-live-drivers").is_dir():      # the stick is building it at this moment
        return Row("wifi", name, NEEDS, "Its driver is being put in right now, which takes a few minutes.",
                   "is getting its driver right now, which takes a few minutes", driver="broadcom",
                   note="Its driver is being put in, a few minutes")
    if m.live:
        return Row("wifi", name, NEEDS, "Needs Broadcom's own driver, which the installer adds: say install.",
                   "needs its driver: say install", driver="broadcom", note="Needs Broadcom's own driver: say install")
    return Row("wifi", name, NEEDS, driver="broadcom",
               does="needs its driver: go online by cable or phone and say “install the Wi-Fi driver”",
               note="Go online by cable and say “install the Wi-Fi driver”")


def _radio(key: str, name: str, off: str, does: str = "works") -> Row:
    """A radio with a driver: it works unless it is switched off."""
    if off == "hard":
        return Row(key, name, LIMITED, does="is switched off by a key or switch on the laptop")
    if off:
        return Row(key, name, LIMITED, does=f"is switched off: say “turn {KEYS[key]} on”")
    return Row(key, name, WORKS, does=does)


def _bluetooth(m: Machine, names: dict[str, str]) -> list[Row]:
    off, chips = m.switched_off("bluetooth"), _bluetooth_devices(m)
    # hci0 is an adapter, hci0:11 something that is connected to it.
    adapters = [a for a in m.members("bluetooth") if re.fullmatch(r"hci\d+", a.name)]
    d, name = chips[0] if chips else None, "Bluetooth"
    if d is not None:       # (what it calls itself is no name: "Wireless_Device")
        known = names.get(d.modalias, "")
        name = part_name(known, d) if "bluetooth" in known.lower() else _with_vendor(name, d)
    if adapters:
        return [_radio("bluetooth", name, off)]
    if d is None:
        # Switched off, by a key or by a program, it is unplugged on some laptops (ThinkPads): only the switch is left.
        return [_radio("bluetooth", name, off)] if off else []
    if any(f[3] for f in d.faces) and not m.has("bluetooth"):
        return [_radio("bluetooth", name, off)]
    return [Row("bluetooth", name, MISSING, does="has no working driver here")]


def _sound(m: Machine, _names) -> list[Row]:
    # 0401 and 0403 are sound cards, 0480 the sound chip of newer AMD laptops. A graphics card has one of its own, for
    # the screen's speakers: that one says nothing about the computer's.
    parts = [d for d in m.pci if d.cls in (0x0401, 0x0403, 0x0480) and (d.vendor, d.device) not in PCI_CAMERAS]
    screens = [d for d in parts if d.vendor in (NVIDIA, ATI)]
    own = [d for d in parts if d not in screens]
    cards = [(c, (c / "device").resolve()) for c in m.members("sound") if re.fullmatch(r"card\d+", c.name)]
    if own:
        cards = [(c, at) for c, at in cards if not any(d.holds(at) for d in screens) and not m.usb_of(at)]
    if cards:
        return [Row("sound", _sound_name(m, cards, own), WORKS)]
    if not own:
        return []
    if any(d.driver for d in own) and not m.has("sound"):
        return [Row("sound", _with_vendor("sound", own[0]), WORKS)]
    if all(d.cls == 0x0480 for d in own):
        return []   # AMD's extra sound chip is on computers that do not use it too
    return [Row("sound", _with_vendor("sound", own[0]), MISSING,
                does="has no working driver here, so the speakers are silent")]


def _sound_name(m: Machine, cards: list[tuple[Path, Path]], own: list[Device]) -> str:
    """The chip on the board that plays it: "Realtek ALC256" (the HDA codec says so)."""
    for card, _at in cards:
        for codec in m.members("sound"):
            if codec.name.startswith(f"hwC{card.name[4:]}D"):
                chip, maker = _read(codec / "chip_name"), _read(codec / "vendor_name")
                if chip and "HDMI" not in chip and not chip.startswith("ID "):
                    return f"{maker} {chip}".strip()
    usb = m.usb_of(cards[0][1])
    if usb:
        return part_name("", usb)
    return _with_vendor("sound", own[0]) if own else "Sound card"


def _brightness(m: Machine, _names) -> list[Row]:
    if not m.has("backlight"):
        return []
    if m.members("backlight"):
        return [Row("brightness", "Screen brightness", WORKS)]
    if not m.laptop:
        return []       # a desktop computer's screen has buttons for it
    if m.safe_graphics:
        return [Row("brightness", "Screen brightness", LIMITED, does="cannot be changed in safe graphics")]
    return [Row("brightness", "Screen brightness", MISSING, does="cannot be changed here")]


def _bits(text: str) -> int:
    """A capability line of an input device: 64-bit words in hex, the highest first."""
    out = 0
    for word in text.split():
        try:
            out = out << 64 | int(word, 16)
        except ValueError:
            return 0
    return out


def _touchpad(m: Machine, _names) -> list[Row]:
    finger, pen, direct = 1 << 0x145, 1 << 0x140, 1 << 1     # BTN_TOOL_FINGER, BTN_TOOL_PEN, INPUT_PROP_DIRECT
    names = []
    for i in m.members("input"):
        if not i.name.startswith("input"):
            continue
        name, keys = plain(_read(i / "name")), _bits(_read(i / "capabilities/key"))
        if keys & finger and not keys & pen and not _bits(_read(i / "properties")) & direct:
            # "ELAN0672:00 04F3:3187 Touchpad": the numbers are for nobody.
            short = " ".join(w for w in name.split() if ":" not in w and "/" not in w)
            return [Row("touchpad", short if "pad" in short.lower() else "Touchpad", WORKS)]    # ("bcm5974")
        names.append(name)
    if not m.has("input") or m.chassis not in WITH_TOUCHPAD:
        return []
    if any(re.search(r"PS/2.*mouse", n, re.IGNORECASE) for n in names):
        return [Row("touchpad", "Touchpad", LIMITED, does="acts as a plain mouse, without two finger scrolling")]
    return [Row("touchpad", "Touchpad", MISSING, does="has no working driver here, so use a mouse")]


def _battery(m: Machine, _names) -> list[Row]:
    return [Row("battery", "Battery", WORKS)] if m.batteries else []      # its maker's code is a name to nobody


def _wired(m: Machine, names: dict[str, str]) -> list[Row]:
    ports = _wired_devices(m)
    if not ports:
        return []
    d = next((p for p in ports if p.driver), ports[0])
    name = "Virtual network" if m.virtual else part_name(names.get(d.modalias, ""), d)
    if d.driver:
        return [Row("wired", name, WORKS)]
    return [Row("wired", name, MISSING, does="has no driver on Linux yet, so use the Wi-Fi")]


def _camera(m: Machine, _names) -> list[Row]:
    # Only videoN gives a picture. A sensor behind Intel's image chip is a v4l-subdevN, with a name of its own.
    seen = [plain(_read(v / "name")) for v in m.members("video4linux") if v.name.startswith("video")]
    seen = [n for n in seen if n and not re.match(r"Intel IPU|ipu\d", n, re.IGNORECASE)]
    if seen:
        name = seen[0].partition(":")[0].strip()     # "Integrated Camera: Integrated C"
        return [Row("camera", name or "Camera", WORKS)]
    pci = next((c for d in m.pci if (c := PCI_CAMERAS.get((d.vendor, d.device)))), None)
    if pci:
        return [Row("camera", pci, MISSING, does="has no full driver on Linux yet, so use a USB camera")]
    usb = next((u for u in m.usb if any(f[0] == 0x0E for f in u.faces)), None)
    if usb is None:
        return []
    name = part_name("", usb) if usb.product else "Camera"
    if any(f[3] for f in usb.faces if f[0] == 0x0E) and not m.has("video4linux"):
        return [Row("camera", name, WORKS)]
    return [Row("camera", name, MISSING, does="has no working driver here")]


def _fingerprint(m: Machine, _names) -> list[Row]:
    for u in m.usb:
        faces = {f[0] for f in u.faces}
        # The same makers make touchpads and touch screens, which are input devices (HID, 03).
        if u.vendor in FINGERPRINT and faces and faces <= {0xFF, 0x0A, 0x02, 0xFE}:
            return [Row("fingerprint", _with_vendor("fingerprint reader", u), LIMITED,
                        "Bombadil does not use it yet: your password opens the computer.", "Bombadil does not use yet",
                        note="Bombadil does not use it yet")]
    return []


def _disk(m: Machine, _names) -> list[Row]:
    for b in _list(m.sys / "block"):
        if not re.match(r"(nvme\d+n|sd|mmcblk\d+$|vd|xvd|hd)", b.name) or _read(b / "removable") == "1":
            continue
        at = (b / "device").resolve()
        if m.usb_of(at) or _read(b / "device/type") == "SD":
            continue
        name = plain(_read(b / "device/model")) or plain(_read(b / "device/name"))
        return [Row("disk", name if name and not m.virtual else "Disk", WORKS)]
    if not (m.sys / "block").is_dir():
        return []
    # No disk of its own to be seen: say why when the reason is one people meet.
    if any(d.vendor == INTEL and d.cls == 0x0104 for d in m.pci):
        return [Row("disk", "Disk behind Intel RST", MISSING, note="Choose AHCI in the computer's setup screen",
                    does="is hidden by Intel RST: choose AHCI in the computer's setup screen")]
    if any(d.cls in (0x0106, 0x0108) and not d.driver for d in m.pci):
        return [Row("disk", "Disk", MISSING, does="has no working driver here")]
    return []


PARTS: tuple[Callable[[Machine, dict[str, str]], list[Row]], ...] = (
    _graphics, _wifi, _bluetooth, _sound, _brightness, _touchpad, _battery, _wired, _camera, _fingerprint, _disk)


def probe(root: str | Path | None = None, *, live: bool | None = None, machine: Machine | None = None,
          names: Callable[[list[str]], dict[str, str]] | None = None) -> list[Row]:
    """The parts of this computer, in the order of KEYS. Never raises: a part that could not be read has no row."""
    m = machine or Machine(root, live)
    try:
        found = (names or database)([d.modalias for d in named_devices(m)])
    except Exception as e:  # noqa: BLE001 - a name is a nicety
        print(f"hardware: the names: {e}", file=sys.stderr)
        found = {}
    rows: list[Row] = []
    for part in PARTS:
        try:
            rows += part(m, found)
        except Exception as e:  # noqa: BLE001 - one odd device never hides the others
            print(f"hardware: {part.__name__.strip('_')}: {e}", file=sys.stderr)
    return rows


# ------------------------------------------------------------------------------------------------- in a sentence

def stands_out(rows: list[Row]) -> list[Row]:
    """What does not simply work, first what can be fixed now. A Wi-Fi chip that nothing can be done about is left out
    when another one has a driver: the adapter its owner was told to buy stands in for it."""
    adapter = any(r.key == "wifi" and r.state in (WORKS, LIMITED) for r in rows)
    return sorted((r for r in rows if r.state != WORKS and not (adapter and r.key == "wifi" and r.state == MISSING)),
                  key=lambda r: (ORDER.index(r.state), r.order))


def _the(r: Row) -> str:
    """"the Wi-Fi", and "Bluetooth", which nobody calls the Bluetooth."""
    return r.noun if r.noun == "Bluetooth" else f"the {r.noun}"


def _sentence(r: Row, does: str = "") -> str:
    """"The Wi-Fi needs its driver: say install." """
    does = does or r.does
    if does.startswith("Bombadil "):
        return f"{does.replace(' use yet', f' use {_the(r)} yet')}."
    said = f"{_the(r)} {does}."
    return said[:1].upper() + said[1:]


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def line(rows: list[Row], live: bool = False) -> str:
    """The whole computer in a sentence or two. The picture has the reasons this one leaves out."""
    if not rows:
        return UNREAD
    out = stands_out(rows)
    # On the stick a newer NVIDIA card works, only slowly, until the install brings its driver. That is no flaw.
    later = [r for r in out if live and r.driver == "nvidia"]
    out = [r for r in out if r not in later]
    if not out:
        return f"Everything works, and {_the(later[0])} {later[0].does}." if later else "Everything works here."
    if len(out) == 1:
        said, more = f"Everything works but {_the(out[0])}, which {out[0].does}.", later[:1]
    else:
        parts = list(dict.fromkeys(map(_the, out)))
        if len(parts) > 4:
            parts = [*parts[:3], f"{len(parts) - 3} other parts"]
        said, more = f"Everything works but {_listed(parts)}.", out[:1]
    both = " ".join([said, *map(_sentence, more)])
    return both if len(both) <= LONGEST else said


def about(rows: list[Row], key: str, live: bool = False) -> str:
    """One part in a sentence: what "will my wifi work" is answered with."""
    noun, mine = KEYS[key], [r for r in rows if r.key == key]
    if not rows:
        return UNREAD
    if not mine and key == "wired":     # most thin laptops; and it is the way online without Wi-Fi
        return "This computer has no network port of its own. A cable in a USB adapter or a dock works too."
    if not mine:
        return f"This computer has no {noun} that Linux can see."
    # One way to be online is enough, but a second graphics chip that waits for its driver is what was asked about.
    good = [r for r in mine if r.state == WORKS]
    if not good or key == "graphics" and len(good) < len(mine):
        # (An adapter that is only switched off comes before the chip inside that waits for its driver.)
        off = [r for r in mine if key == "wifi" and r.state == LIMITED]
        return _sentence((off or stands_out(mine))[0])
    if key == "sound":      # a driver is all that can be seen from here
        return "The sound has its driver here. Play something to hear whether the speakers do too."
    # The installed system is this one, with the same drivers, and the installer adds Broadcom's when it is that.
    return _sentence(good[0], "works here" + (", and it will once Bombadil is installed" if live else ""))


# ------------------------------------------------------------------------------------------------- drivers

def drivers(root: str | Path | None = None, *, machine: Machine | None = None,
            names: Callable[[list[str]], dict[str, str]] | None = None) -> list[tuple[str, str, str]]:
    """The driver sets this computer needs beyond what is in Linux: (set, device, what), NVIDIA's first. By the hardware
    and not by what runs now, because the live stick asks for the system that is about to be installed."""
    m = machine or Machine(root)
    asked = os.environ.get("BOMBADIL_DRIVERS", "").replace(",", " ").split()
    devices = {"nvidia": next((d for d in _gpus(m) if _open_nvidia(d)), None),
               "broadcom": next(iter(needs_broadcom(m)), None)}
    wanted = [s for s in WHAT if s in asked] if asked else [s for s in WHAT if devices[s] is not None]
    out: list[tuple[str, str, str]] = []
    for s in wanted:
        d = devices[s]
        if d is None:           # only BOMBADIL_DRIVERS says so
            name = UNNAMED[s]
        elif s == "broadcom":
            name = WL[d.device]
        else:                   # nobody waits for this one with a finger on a key, so the name gets longer to come
            ask = [d.modalias]
            name = graphics_name((names(ask) if names else database(ask, within=2.0)).get(d.modalias, ""), d)
        out.append((s, plain(name), WHAT[s]))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bombadil.hardware",
                                 description="What this computer is made of, and what works on it.")
    ap.add_argument("--sys", metavar="DIR", help="read this folder instead of /sys")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--drivers", action="store_true", help="the driver sets it needs: SET, DEVICE, WHAT, with tabs")
    how.add_argument("--json", action="store_true", help="the rows as JSON")
    a = ap.parse_args(argv)
    m = Machine(a.sys)
    if a.drivers:
        for row in drivers(machine=m):
            print("\t".join(row))
        return 0
    t = time.monotonic()
    rows = probe(machine=m)
    if a.json:
        print(json.dumps({"model": m.model, "live": m.live, "line": line(rows, m.live),
                          "ms": round((time.monotonic() - t) * 1000), "rows": [r.public() for r in rows]},
                         indent=2, ensure_ascii=False))
        return 0
    wide = max((len(r.name) for r in rows), default=0)
    for r in rows:
        head = KEYS[r.key][:1].upper() + KEYS[r.key][1:]
        print(f"{head:<19} {r.name:<{wide}}  {r.state:<8} {r.text}")
    print(f"\n{line(rows, m.live)}" if rows else line(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
