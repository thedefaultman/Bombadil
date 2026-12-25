"""Made-up /sys trees in the shape of real ones, for tests/test_hardware.py and the tests of what is said about it.

The laptops here have the ids, drivers and interfaces of machines people have; the names are what udev's hardware
database answers for those ids, so nothing here asks the database of the computer the tests run on.
"""

import os
from pathlib import Path

NAMES = {
    "pci:v00008086d00009A49": "TigerLake-LP GT2 [Iris Xe Graphics]",
    "pci:v00008086d00009A60": "TigerLake-H GT1 [UHD Graphics]",
    "pci:v00008086d0000591B": "Kaby Lake-H GT2 [HD Graphics 630]",
    "pci:v00008086d00000A2E": "Haswell-ULT Integrated Graphics Controller",
    "pci:v00008086d0000161E": "Broadwell-Y GT2 [HD Graphics 5300]",
    "pci:v00001002d00001681": "Rembrandt [Radeon 680M]",
    "pci:v00001002d000015BF": "Phoenix1",
    "pci:v000010DEd00002560": "GA106M [GeForce RTX 3060 Mobile / Max-Q]",
    "pci:v000010DEd00002860": "AD106M [GeForce RTX 4070 Max-Q / Mobile]",
    "pci:v000010DEd00001C20": "GP106M [GeForce GTX 1060 Mobile]",
    "pci:v00008086d0000A0F0": "Wi-Fi 6 AX201",
    "pci:v00008086d000043F0": "500 Series Chipset Family CNVi Wi-Fi",
    "pci:v000014C3d00000616": "MT7922 802.11ax PCI Express Wireless Network Adapter",
    "pci:v000014C3d00007927": "MT7927 802.11be 320MHz 2x2 PCIe Wireless Network Adapter [Filogic 380]",
    "pci:v000017CBd00001103": "QCNFA765 Wireless Network Adapter",
    "pci:v000010ECd0000C822": "RTL8822CE 802.11ac PCIe Wireless Network Adapter",
    "pci:v000014E4d000043A0": "BCM4360 802.11ac Dual Band Wireless Network Adapter",
    "pci:v000014E4d000043A3": "BCM4350 802.11ac Wireless Network Adapter",
    "pci:v000014E4d00004331": "BCM4331 802.11a/b/g/n",
    "pci:v000014E4d00004318": "BCM4318 [AirForce One 54g] 802.11g Wireless LAN Controller",
    "pci:v000010ECd00008168": "RTL8111/8168/8211/8411 PCI Express Gigabit Ethernet Controller",
    "pci:v00008086d000015FB": "Ethernet Connection (13) I219-LM",
    "usb:v8087p0026": "AX201 Bluetooth",
}
TOUCHPAD = "e520 10000 0 0 0 0"       # BTN_TOOL_FINGER and its kin, as a Synaptics touchpad has them
MOUSE = "70000 0 0 0 0"
BT = (0xE0, 1, 1)
AMD_AUDIO = (0x1022, 0x15E3, 0x0403, "snd_hda_intel")
CIRRUS = ("CS4208", "Cirrus Logic")


def names(modaliases: list[str]) -> dict[str, str]:
    return {m: NAMES[m] for m in modaliases if m in NAMES}


class Sys:
    """A tree at `where`/sys, with `where`/proc and `where`/run beside it."""

    def __init__(self, where: Path):
        self.where, self.root = where, where / "sys"
        for d in ("bus/pci/devices", "bus/usb/devices", "class/net", "class/rfkill", "class/input", "class/backlight",
                  "class/power_supply", "class/dmi/id", "block"):
            (self.root / d).mkdir(parents=True)
        self.cmdline("BOOT_IMAGE=/vmlinuz-linux quiet splash")

    # -- the parts of a tree --

    def write(self, path: Path, **files) -> Path:
        path.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (path / name).write_text(f"{text}\n")
        return path

    def link(self, at: Path, to: Path) -> None:
        at.parent.mkdir(parents=True, exist_ok=True)
        at.symlink_to(os.path.relpath(to, at.parent))

    def driver(self, dev: Path, bus: str, name: str) -> None:
        if name:
            self.link(dev / "driver", self.write(self.root / "bus" / bus / "drivers" / name))

    def pci(self, addr: str, vendor: int, device: int, cls: int, driver: str = "", sub=(0x17AA, 0x1234),
            **files) -> Path:
        dev = self.write(self.root / "devices/pci0000:00" / f"0000:{addr}", vendor=f"0x{vendor:04x}",
                         device=f"0x{device:04x}", subsystem_vendor=f"0x{sub[0]:04x}",
                         subsystem_device=f"0x{sub[1]:04x}", **files)
        (dev / "class").write_text(f"0x{cls:04x}00\n")
        self.driver(dev, "pci", driver)
        self.link(self.root / "bus/pci/devices" / f"0000:{addr}", dev)
        return dev

    def usb(self, port: str, vendor: int, product: int, name: str = "", faces=((0xFF, 0, 0, ""),), cls: int = 0,
            at: Path | None = None) -> Path:
        """`faces`: (class, subclass, protocol, driver) of each interface."""
        dev = self.write((at or self.root / "devices/pci0000:00/0000:00:14.0/usb1") / port, idVendor=f"{vendor:04x}",
                         idProduct=f"{product:04x}", bDeviceClass=f"{cls:02x}", **({"product": name} if name else {}))
        self.link(self.root / "bus/usb/devices" / port, dev)
        for i, (c, s, p, driver) in enumerate(faces):
            face = self.write(dev / f"{port}:1.{i}", bInterfaceClass=f"{c:02x}", bInterfaceSubClass=f"{s:02x}",
                              bInterfaceProtocol=f"{p:02x}")
            self.driver(face, "usb", driver)
            self.link(self.root / "bus/usb/devices" / face.name, face)
        return dev

    def cls(self, kind: str, name: str, at: Path | None = None, /, **files) -> Path:
        """A device of a class (class/net/wlan0) that hangs beneath `at`."""
        dev = self.write((at or self.root / "devices/virtual") / kind / name, **files)
        if at is not None:
            self.link(dev / "device", at)
        self.link(self.root / "class" / kind / name, dev)
        return dev

    def wlan(self, at: Path, name: str = "wlan0") -> None:
        (self.cls("net", name, at) / "wireless").mkdir()

    def rfkill(self, kind: str, hard: int = 0, soft: int = 0) -> None:
        n = len(list((self.root / "class/rfkill").iterdir()))
        self.cls("rfkill", f"rfkill{n}", type=kind, hard=hard, soft=soft)

    def input(self, name: str, keys: str, properties: str = "0") -> None:
        n = len(list((self.root / "class/input").iterdir()))
        dev = self.cls("input", f"input{n}", name=name, properties=properties)
        self.write(dev / "capabilities", key=keys)

    def hda(self, at: Path, card: int, chip: str = "", maker: str = "") -> None:
        self.cls("sound", f"card{card}", at, id="PCH")
        if chip:
            self.cls("sound", f"hwC{card}D0", at, chip_name=chip, vendor_name=maker)

    def machine(self, maker: str, product: str, version: str = "", chassis: int = 10) -> None:
        self.write(self.root / "class/dmi/id", sys_vendor=maker, product_name=product, product_version=version,
                   chassis_type=chassis)

    def battery(self) -> None:
        self.cls("power_supply", "BAT0", type="Battery", manufacturer="LGC", model_name="5B10W13930", present=1,
                 capacity=80, status="Discharging")

    def cmdline(self, text: str) -> None:
        self.write(self.where / "proc", cmdline=text)

    def live(self) -> "Sys":
        """As the USB stick starts it."""
        (self.where / "run/archiso").mkdir(parents=True)
        return self

    # -- what every laptop here has --

    def laptop(self, screen: Path, codec: tuple[str, str] = ("ALC257", "Realtek"), camera: bool = True,
               touchpad: str = "SYNA8009:00 06CB:CE57 Touchpad",
               audio=(0x8086, 0xA0C8, 0x0401, "sof-audio-pci-intel-tgl")):
        self.cls("backlight", "backlight0", screen, type="raw", max_brightness=1000, brightness=500)
        self.hda(self.pci("00:1f.3", *audio), 0, *codec)
        self.input(touchpad, TOUCHPAD, "5")
        self.input("AT Translated Set 2 keyboard", "402000000 3803078f800d001 feffffdfffefffff fffffffffffffffe")
        self.battery()
        if camera:
            at = self.usb("1-6", 0x04F2, 0xB6EA, "Integrated Camera", ((0x0E, 1, 0, "uvcvideo"),))
            self.cls("video4linux", "video0", at / "1-6:1.0", name="Integrated Camera: Integrated C")
        disk = self.pci("05:00.0", 0x144D, 0xA808, 0x0108, "nvme")
        nvme = self.write(disk / "nvme/nvme0", model="Samsung SSD 970 EVO Plus 1TB")
        block = self.write(nvme / "nvme0n1", removable=0)
        self.link(block / "device", nvme)
        self.link(self.root / "block/nvme0n1", block)

    def bluetooth(self, vendor: int, product: int, name: str = "", port: str = "1-10") -> Path:
        dev = self.usb(port, vendor, product, name, ((*BT, "btusb"), (*BT, "btusb")), cls=0xE0)
        self.cls("bluetooth", "hci0", dev / f"{port}:1.0")
        return dev


# -- laptops --

def intel(where: Path) -> Sys:
    """A ThinkPad X1 Carbon Gen 9: everything of Intel's, and a fingerprint reader."""
    s = Sys(where)
    s.machine("LENOVO", "20XW00ABCD", "ThinkPad X1 Carbon Gen 9")
    s.laptop(s.pci("00:02.0", 0x8086, 0x9A49, 0x0300, "i915", boot_vga=1))
    s.wlan(s.pci("00:14.3", 0x8086, 0xA0F0, 0x0280, "iwlwifi", sub=(0x8086, 0x0074)))
    s.bluetooth(0x8087, 0x0026)
    s.rfkill("wlan")
    s.rfkill("bluetooth")
    return s


def amd(where: Path) -> Sys:
    """A ThinkPad T14 Gen 3 with AMD: Qualcomm's Wi-Fi, a network port, and the sound chip beside the sound card."""
    s = Sys(where)
    s.machine("LENOVO", "21CF00ABCD", "ThinkPad T14 Gen 3")
    s.laptop(s.pci("33:00.0", 0x1002, 0x1681, 0x0300, "amdgpu", boot_vga=1), audio=AMD_AUDIO)
    s.hda(s.pci("33:00.1", 0x1002, 0x1640, 0x0403, "snd_hda_intel"), 1, "R6xx HDMI", "ATI")
    s.pci("33:00.5", 0x1022, 0x15E2, 0x0480, "snd_pci_acp6x")
    s.wlan(s.pci("01:00.0", 0x17CB, 0x1103, 0x0280, "ath11k_pci"))
    s.pci("02:00.0", 0x10EC, 0x8168, 0x0200, "r8169")
    s.bluetooth(0x0489, 0xE0D0)
    return s


def rtx3060(where: Path) -> Sys:
    """A Legion 5i: the desktop is on Intel's chip, and beside it is an RTX 3060."""
    s = Sys(where)
    s.machine("LENOVO", "82JM", "Legion 5 17ITH6H")
    s.laptop(s.pci("00:02.0", 0x8086, 0x9A60, 0x0300, "i915", boot_vga=1))
    s.pci("01:00.0", 0x10DE, 0x2560, 0x0300, "nouveau", boot_vga=0)
    s.hda(s.pci("01:00.1", 0x10DE, 0x228E, 0x0403, "snd_hda_intel"), 1, "GPU 9e HDMI/DP", "Nvidia")
    s.wlan(s.pci("00:14.3", 0x8086, 0x43F0, 0x0280, "iwlwifi"))
    s.bluetooth(0x8087, 0x0026)
    return s


def rtx4070(where: Path) -> Sys:
    """A Ryzen laptop with an RTX 4070 and MediaTek's MT7922."""
    s = Sys(where)
    s.machine("ASUSTeK COMPUTER INC.", "ROG Zephyrus G14 GA402XI_GA402XI")
    s.laptop(s.pci("65:00.0", 0x1002, 0x15BF, 0x0300, "amdgpu", boot_vga=1), audio=AMD_AUDIO)
    s.pci("01:00.0", 0x10DE, 0x2860, 0x0302, "nouveau")
    s.wlan(s.pci("02:00.0", 0x14C3, 0x0616, 0x0280, "mt7921e"))
    s.bluetooth(0x13D3, 0x3568, "Wireless_Device")
    return s


def gtx1060(where: Path) -> Sys:
    """A gaming laptop of 2016: a GTX 1060, and Realtek's Wi-Fi."""
    s = Sys(where)
    s.machine("Micro-Star International Co., Ltd.", "GE62VR 6RF")
    s.laptop(s.pci("00:02.0", 0x8086, 0x591B, 0x0300, "i915", boot_vga=1))
    s.pci("01:00.0", 0x10DE, 0x1C20, 0x0300, "nouveau", boot_vga=0)
    s.wlan(s.pci("03:00.0", 0x10EC, 0xC822, 0x0280, "rtw_8822ce"))
    s.bluetooth(0x0BDA, 0xB00C, "Realtek Bluetooth Adapter")
    return s


def macbook_bcm4360(where: Path) -> Sys:
    """A MacBook Pro of 2014: a BCM4360 behind Linux's bus bridge, with no driver that runs it, and Apple's camera."""
    s = Sys(where)
    s.machine("Apple Inc.", "MacBookPro11,1", "1.0", chassis=9)
    s.laptop(s.pci("00:02.0", 0x8086, 0x0A2E, 0x0300, "i915", boot_vga=1), CIRRUS, camera=False, touchpad="bcm5974")
    s.pci("02:00.0", 0x14E4, 0x1570, 0x0480)
    s.pci("03:00.0", 0x14E4, 0x43A0, 0x0280, "bcma-pci-bridge", sub=(0x106B, 0x0134))
    s.bluetooth(0x05AC, 0x8289, "Bluetooth USB Host Controller")
    return s


def macbook_bcm4350(where: Path) -> Sys:
    """A MacBook of 2015: a BCM4350, which brcmfmac drives."""
    s = Sys(where)
    s.machine("Apple Inc.", "MacBook8,1", "1.0", chassis=9)
    s.laptop(s.pci("00:02.0", 0x8086, 0x161E, 0x0300, "i915", boot_vga=1), CIRRUS, touchpad="Apple SPI Touchpad")
    s.wlan(s.pci("02:00.0", 0x14E4, 0x43A3, 0x0280, "brcmfmac", sub=(0x106B, 0x0131)))
    return s


def vm(where: Path) -> Sys:
    """A QEMU guest: a virtual screen, a virtual cable, a virtual disk."""
    s = Sys(where)
    s.machine("QEMU", "Standard PC (Q35 + ICH9, 2009)", "pc-q35-9.0", chassis=1)
    s.pci("00:02.0", 0x1AF4, 0x1050, 0x0300, "virtio-pci", boot_vga=1)
    s.pci("00:03.0", 0x1AF4, 0x1041, 0x0200, "virtio-pci")
    block = s.write(s.pci("00:04.0", 0x1AF4, 0x1042, 0x0100, "virtio-pci") / "virtio2/block/vda", removable=0)
    s.link(s.root / "block/vda", block)
    return s
