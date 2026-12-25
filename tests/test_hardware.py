"""What this computer is made of (hardware.py), on made-up /sys trees of real laptops (fake_sys.py)."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import fake_sys
import pytest

from bombadil import cards, hardware
from bombadil.hardware import LIMITED, MISSING, NEEDS, WORKS

SRC = Path(__file__).resolve().parents[1] / "src"
LAPTOPS = (fake_sys.intel, fake_sys.amd, fake_sys.rtx3060, fake_sys.rtx4070, fake_sys.gtx1060,
           fake_sys.macbook_bcm4360, fake_sys.macbook_bcm4350)


@pytest.fixture(autouse=True)
def _no_overrides(monkeypatch):
    monkeypatch.delenv("BOMBADIL_DRIVERS", raising=False)
    monkeypatch.delenv("BOMBADIL_SYS", raising=False)


def probe(s: fake_sys.Sys) -> list[hardware.Row]:
    return hardware.probe(s.root, names=fake_sys.names)


def rows(s: fake_sys.Sys) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for r in probe(s):
        out.setdefault(r.key, []).append((r.name, r.state))
    return out


def one(s: fake_sys.Sys, key: str) -> hardware.Row:
    found = [r for r in probe(s) if r.key == key]
    assert len(found) == 1, found
    return found[0]


def said(s: fake_sys.Sys) -> str:
    return hardware.line(probe(s), hardware.Machine(s.root).live)


def drivers(s: fake_sys.Sys) -> list[tuple[str, str, str]]:
    return hardware.drivers(s.root, names=fake_sys.names)


# -- whole laptops --

def test_an_intel_laptop_works_and_every_part_has_a_plain_name(tmp_path):
    s = fake_sys.intel(tmp_path)
    assert rows(s) == {
        "graphics": [("Intel Iris Xe Graphics", WORKS)], "wifi": [("Intel Wi-Fi 6 AX201", WORKS)],
        "bluetooth": [("Intel AX201 Bluetooth", WORKS)], "sound": [("Realtek ALC257", WORKS)],
        "brightness": [("Screen brightness", WORKS)], "touchpad": [("Touchpad", WORKS)],
        "battery": [("Battery", WORKS)], "camera": [("Integrated Camera", WORKS)],
        "disk": [("Samsung SSD 970 EVO Plus 1TB", WORKS)]}
    assert said(s) == "Everything works here."
    assert drivers(s) == []
    assert hardware.Machine(s.root).model == "ThinkPad X1 Carbon Gen 9"


def test_an_amd_laptop_with_qualcomm_wifi(tmp_path):
    s = fake_sys.amd(tmp_path)
    got = rows(s)
    assert got["graphics"] == [("AMD Radeon 680M", WORKS)]
    assert got["wifi"] == [("Qualcomm QCNFA765", WORKS)]
    assert got["sound"] == [("Realtek ALC257", WORKS)]      # the board's chip, not the graphics chip's HDMI
    assert got["wired"] == [("Realtek RTL8111 Gigabit Ethernet", WORKS)]
    assert said(s) == "Everything works here."
    assert drivers(s) == []


def test_a_newer_nvidia_beside_intel_gets_its_driver_with_the_install(tmp_path):
    s = fake_sys.rtx3060(tmp_path).live()
    desktop, nvidia = [r for r in probe(s) if r.key == "graphics"]
    assert (desktop.name, desktop.state) == ("Intel UHD Graphics", WORKS)
    assert (nvidia.name, nvidia.state) == ("GeForce RTX 3060", NEEDS)
    assert nvidia.text == ("The desktop runs on the Intel chip, and this one gets NVIDIA's open driver when you "
                           "install.")
    assert said(s) == "Everything works, and the GeForce RTX 3060 gets NVIDIA's open driver when you install."
    assert drivers(s) == [("nvidia", "GeForce RTX 3060", "NVIDIA's open driver")]


def test_the_same_laptop_once_installed(tmp_path):
    s = fake_sys.rtx3060(tmp_path)
    assert [r.state for r in probe(s) if r.key == "graphics"] == [WORKS, NEEDS]     # the driver did not go in
    assert said(s) == ("Everything works but the GeForce RTX 3060, which needs NVIDIA's open driver: "
                       "say “install the NVIDIA driver”.")
    link = s.root / "devices/pci0000:00/0000:01:00.0/driver"
    link.unlink()
    s.driver(link.parent, "pci", "nvidia")
    assert [r.state for r in probe(s) if r.key == "graphics"] == [WORKS, WORKS]
    assert said(s) == "Everything works here."
    assert [d[0] for d in drivers(s)] == ["nvidia"]     # the hardware still wants it: a reinstall asks again


def test_a_newer_nvidia_beside_amd_and_mediatek_wifi(tmp_path):
    s = fake_sys.rtx4070(tmp_path).live()
    got = rows(s)
    assert got["graphics"] == [("AMD Radeon graphics", WORKS), ("GeForce RTX 4070", NEEDS)]
    assert got["wifi"] == [("MediaTek MT7922", WORKS)]
    assert "The desktop runs on the AMD chip" in probe(s)[1].text
    assert drivers(s) == [("nvidia", "GeForce RTX 4070", "NVIDIA's open driver")]
    assert hardware.Machine(s.root).model == "ROG Zephyrus G14 GA402XI"


@pytest.mark.parametrize("live", [True, False])
def test_an_older_nvidia_stays_on_the_open_driver(tmp_path, live):
    s = fake_sys.gtx1060(tmp_path)
    if live:
        s.live()
    nvidia = [r for r in probe(s) if r.key == "graphics"][1]
    assert (nvidia.name, nvidia.state) == ("GeForce GTX 1060", LIMITED)
    assert nvidia.text.endswith("this one works with the open driver, at a low speed.")
    assert drivers(s) == []
    assert rows(s)["wifi"] == [("Realtek RTL8822CE", WORKS)]
    assert said(s) == "Everything works but the GeForce GTX 1060, which runs at a low speed with the open driver."


def test_a_macbook_whose_wifi_needs_broadcoms_driver(tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path).live()
    wifi = one(s, "wifi")
    assert (wifi.name, wifi.state) == ("Broadcom BCM4360", NEEDS)       # although a driver is bound: the bus's
    assert wifi.text == "Needs Broadcom's own driver, which the installer adds: say install."
    assert drivers(s) == [("broadcom", "BCM4360", "Broadcom's own Wi-Fi driver")]
    assert (one(s, "camera").name, one(s, "camera").state) == ("FaceTime HD camera", MISSING)
    assert said(s) == "Everything works but the Wi-Fi and the camera. The Wi-Fi needs its driver: say install."


def test_the_same_macbook_once_the_stick_has_built_the_driver(tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path).live()
    building = s.where / "run/bombadil-live-drivers"
    building.mkdir()
    assert one(s, "wifi").text == "Its driver is being put in right now, which takes a few minutes."
    building.rmdir()
    chip = s.root / "devices/pci0000:00/0000:03:00.0"
    (chip / "driver").unlink()
    s.driver(chip, "pci", "wl")
    s.wlan(chip)
    assert (one(s, "wifi").state, one(s, "wifi").text) == (WORKS, "Works with Broadcom's own driver.")
    assert [d[0] for d in drivers(s)] == ["broadcom"]   # the system that is about to be installed needs it too


def test_a_macbook_whose_broadcom_chip_linux_drives_itself(tmp_path):
    s = fake_sys.macbook_bcm4350(tmp_path)
    assert rows(s)["wifi"] == [("Broadcom BCM4350", WORKS)]
    assert drivers(s) == []


def test_a_virtual_machine(tmp_path):
    s = fake_sys.vm(tmp_path)
    assert rows(s) == {"graphics": [("Virtual screen", WORKS)], "wired": [("Virtual network", WORKS)],
                       "disk": [("Disk", WORKS)]}
    assert "virtual machine" in one(s, "graphics").text
    assert said(s) == "Everything works here."
    assert drivers(s) == []


@pytest.mark.parametrize("live", [True, False])
def test_every_row_can_be_shown(tmp_path, live):
    """The limits of a card's box, and the rules of the words: whole sentences, no dash, no exclamation mark."""
    trees = []
    for make in LAPTOPS:
        trees.append(make(tmp_path / make.__name__))
    broken = trees[0]
    for driver in ("devices/pci0000:00/0000:00:14.3/driver", "devices/pci0000:00/0000:00:02.0/driver",
                   "devices/pci0000:00/0000:00:1f.3/driver"):
        (broken.root / driver).unlink()
    for gone in ("class/net/wlan0", "class/sound/card0", "class/sound/hwC0D0", "class/video4linux/video0",
                 "class/backlight/backlight0", "class/input/input0", "class/bluetooth/hci0"):
        (broken.root / gone).unlink()
    off = trees[1]
    off.rfkill("wlan", hard=1)
    off.rfkill("bluetooth", soft=1)
    off.usb("1-9", 0x06CB, 0x00FC)
    trees[2].cmdline("quiet nomodeset")
    states = set()
    for s in trees:
        if live:
            s.live()
        for r in probe(s):
            states.add(r.state)
            assert r.name and len(r.name) <= cards.MAX_SUB and len(r.note) <= cards.MAX_SUB, r
            for words in (r.text, hardware._sentence(r)):
                assert words[0].isupper() and words.endswith(".") and not words.endswith("..") and "  " not in words
                assert not any(c in words for c in "!–—") and "please" not in words.lower()
        assert len(said(s)) <= cards.MAX_SAY
    assert states == {WORKS, LIMITED, NEEDS, MISSING}
    assert [r.key for r in probe(broken) if r.state == MISSING] == ["wifi", "bluetooth", "sound", "brightness",
                                                                    "touchpad", "camera"]


# -- graphics --

def test_turing_is_where_nvidias_open_driver_starts(tmp_path):
    for i, (device, wanted) in enumerate({0x1DBA: [], 0x1E02: ["nvidia"], 0x2182: ["nvidia"], 0x139B: []}.items()):
        s = fake_sys.Sys(tmp_path / str(i))
        s.pci("01:00.0", 0x10DE, device, 0x0300, "nouveau", boot_vga=1)
        assert [d[0] for d in drivers(s)] == wanted, hex(device)


def test_a_card_on_its_own_does_not_speak_of_another_chip(tmp_path):
    s = fake_sys.Sys(tmp_path).live()
    s.pci("01:00.0", 0x10DE, 0x2560, 0x0300, "nouveau", boot_vga=1)
    assert one(s, "graphics").text == "Gets NVIDIA's open driver when you install."


def test_an_nvidia_audio_chip_is_not_a_graphics_card(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.pci("01:00.1", 0x10DE, 0x228E, 0x0403, "snd_hda_intel")
    assert drivers(s) == []


def test_safe_graphics_says_so(tmp_path):
    s = fake_sys.intel(tmp_path)
    s.cmdline("BOOT_IMAGE=/vmlinuz-linux nomodeset quiet")
    (s.root / "devices/pci0000:00/0000:00:02.0/driver").unlink()
    (s.root / "class/backlight/backlight0").unlink()
    assert (one(s, "graphics").state, one(s, "graphics").text) == (
        LIMITED, "This is safe graphics: it runs without its own driver, so it is slower.")
    assert one(s, "brightness").text == "Cannot be changed in safe graphics."
    assert said(s) == ("Everything works but the graphics chip and the brightness. "
                       "The graphics chip runs in safe graphics, so it is slower.")


def test_safe_graphics_does_not_hide_the_driver_that_comes_with_the_install(tmp_path):
    s = fake_sys.rtx3060(tmp_path).live()
    s.cmdline("nomodeset")
    assert [r.state for r in probe(s) if r.key == "graphics"] == [LIMITED, NEEDS]
    assert [d[0] for d in drivers(s)] == ["nvidia"]


def test_a_graphics_chip_with_no_driver(tmp_path):
    s = fake_sys.intel(tmp_path)
    (s.root / "devices/pci0000:00/0000:00:02.0/driver").unlink()
    assert one(s, "graphics").state == LIMITED
    assert said(s) == "Everything works but the graphics chip, which runs without its own driver, so it is slow."


@pytest.mark.parametrize(("vendor", "model", "want"), [
    (0x10DE, "GA106M [GeForce RTX 3060 Mobile / Max-Q]", "GeForce RTX 3060"),
    (0x10DE, "AD107M [GeForce RTX 4060 Max-Q / Mobile]", "GeForce RTX 4060"),
    (0x10DE, "GA107GLM [RTX A2000 Mobile]", "NVIDIA RTX A2000"),
    (0x10DE, "", "NVIDIA 1234"),
    (0x1002, "Cezanne [Radeon Vega Series / Radeon Vega Mobile Series]", "AMD Radeon Vega Series"),
    (0x1002, "Strix [Radeon 880M / 890M]", "AMD Radeon 880M/890M"),
    (0x1002, "Navi 33 [Radeon RX 7600/7600 XT/7600M XT/7600S/7700S / PRO W7600]", "AMD Radeon RX 7600 series"),
    (0x8086, "Meteor Lake-P [Intel Arc Graphics]", "Intel Arc Graphics"),
    (0x8086, "Haswell-ULT Integrated Graphics Controller", "Intel graphics"),
    (0x1A03, "ASPEED Graphics Family", "ASPEED Graphics Family"),
    (0x5143, "", "5143:1234"),
])
def test_the_name_of_a_graphics_chip(vendor, model, want):
    assert hardware.graphics_name(model, hardware.Device(Path("/x"), vendor, 0x1234, 0x0300)) == want


# -- Wi-Fi --

@pytest.mark.parametrize(("vendor", "model", "want"), [
    (0x8086, "Wi-Fi 6 AX200", "Intel Wi-Fi 6 AX200"),
    (0x8086, "Alder Lake-P PCH CNVi WiFi", "Intel Wi-Fi"),
    (0x8086, "Wireless 8265 / 8275", "Intel Wireless 8265 / 8275"),
    (0x14C3, "MT7925 802.11be 160MHz 2x2 PCIe Wireless Network Adapter [Filogic 360]", "MediaTek MT7925"),
    (0x10EC, "RTL8852AE 802.11ax PCIe Wireless Network Adapter", "Realtek RTL8852AE"),
    (0x168C, "QCA6174 802.11ac Wireless Network Adapter", "Qualcomm QCA6174"),
    (0x14E4, "BCM43224 802.11a/b/g/n", "Broadcom BCM43224"),
    (0x11AB, "88W8897 [AVASTAR] 802.11ac Wireless", "Marvell 88W8897 Wireless"),
    (0x14C3, "", "MediaTek 0001"),
])
def test_the_name_of_a_wifi_chip(vendor, model, want):
    assert hardware.wifi_name(model, hardware.Device(Path("/x"), vendor, 1, 0x0280)) == want


@pytest.mark.parametrize("device", [0x4315, 0x4331, 0x4358, 0x4359, 0x4360, 0x4365, 0x43A0, 0x43B1])
def test_broadcom_chips_that_need_broadcoms_driver(tmp_path, device):
    s = fake_sys.Sys(tmp_path)
    s.pci("03:00.0", 0x14E4, device, 0x0280, "bcma-pci-bridge")
    assert [(d[0], d[1][:4]) for d in drivers(s)] == [("broadcom", "BCM4")]


@pytest.mark.parametrize(("device", "driver"), [
    (0x4727, "bcma-pci-bridge"), (0x4353, "bcma-pci-bridge"), (0x4357, "bcma-pci-bridge"),      # brcmsmac
    (0x43A3, "brcmfmac"), (0x43BA, "brcmfmac"), (0x43EC, "brcmfmac"), (0x4425, ""), (0x4318, "b43-pci-bridge"),
])
def test_broadcom_chips_that_are_left_to_linux(tmp_path, device, driver):
    """`wl` would claim every one of these; its package switches off the driver that runs them."""
    s = fake_sys.Sys(tmp_path)
    s.pci("03:00.0", 0x14E4, device, 0x0280, driver)
    assert drivers(s) == []


def test_two_chips_share_an_id_and_only_one_needs_broadcoms_driver(tmp_path):
    for name, sub, wanted in (("bcm43142", (0x1028, 0x0018), ["broadcom"]), ("bcm4366", (0x14E4, 0x4365), [])):
        s = fake_sys.Sys(tmp_path / name)
        s.pci("03:00.0", 0x14E4, 0x4365, 0x0280, "", sub=sub)
        assert [d[0] for d in drivers(s)] == wanted


def test_a_broadcom_chip_somebody_got_running_is_left_alone(tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path)
    s.wlan(s.write(s.root / "devices/pci0000:00/0000:03:00.0/bcma0:0"))     # b43, with firmware put in by hand
    assert one(s, "wifi").state == WORKS
    assert drivers(s) == []


def test_an_old_broadcom_chip_whose_firmware_linux_does_not_have(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.pci("03:00.0", 0x14E4, 0x4318, 0x0280, "b43-pci-bridge")
    assert (one(s, "wifi").state, one(s, "wifi").text) == (
        MISSING, "Needs firmware Linux does not carry, so use a USB Wi-Fi adapter or your phone's USB sharing.")


def test_a_wifi_chip_with_no_driver_at_all(tmp_path):
    s = fake_sys.intel(tmp_path)
    (s.root / "class/net/wlan0").unlink()
    (s.root / "bus/pci/devices/0000:00:14.3").unlink()
    s.pci("04:00.0", 0x14C3, 0x7927, 0x0280)
    assert (one(s, "wifi").name, one(s, "wifi").state) == ("MediaTek MT7927", MISSING)
    assert said(s) == ("Everything works but the Wi-Fi, which has no driver on Linux yet, so use a USB Wi-Fi adapter "
                       "or your phone's USB sharing.")
    assert drivers(s) == []


def test_a_laptop_with_no_wifi_in_sight_is_not_told_that_everything_works(tmp_path):
    s = fake_sys.intel(tmp_path)
    (s.root / "class/net/wlan0").unlink()
    (s.root / "bus/pci/devices/0000:00:14.3").unlink()
    assert (one(s, "wifi").name, one(s, "wifi").state) == ("Wi-Fi", MISSING)
    assert said(s) == ("Everything works but the Wi-Fi, which was not found, so use a USB Wi-Fi adapter or your "
                       "phone's USB sharing.")
    s.rfkill("wlan", hard=1)        # or the switch took it off the bus
    assert one(s, "wifi").text == "Switched off by a key or switch on the laptop."
    assert drivers(s) == []
    assert "wifi" not in rows(fake_sys.vm(tmp_path / "vm"))
    desktop = fake_sys.Sys(tmp_path / "desktop")
    desktop.machine("Acme", "Tower", chassis=3)
    assert "wifi" not in rows(desktop)


def test_a_driver_that_did_not_get_as_far_as_a_network_card(tmp_path):
    s = fake_sys.intel(tmp_path)
    (s.root / "class/net/wlan0").unlink()
    assert one(s, "wifi").state == LIMITED
    (s.root / "class/net").rmdir()      # with nothing to look in, a bound driver is taken at its word
    assert one(s, "wifi").state == WORKS


@pytest.mark.parametrize(("kind", "key"), [("wlan", "wifi"), ("bluetooth", "bluetooth")])
def test_a_radio_that_is_switched_off(tmp_path, kind, key):
    s = fake_sys.intel(tmp_path)
    s.rfkill(kind, soft=1)
    assert one(s, key).state == LIMITED
    assert one(s, key).text == f"Switched off: say “turn {hardware.KEYS[key]} on”."
    s.rfkill(kind, hard=1)
    assert one(s, key).text == "Switched off by a key or switch on the laptop."
    noun = {"wifi": "the Wi-Fi", "bluetooth": "Bluetooth"}[key]
    assert said(s) == f"Everything works but {noun}, which is switched off by a key or switch on the laptop."


def test_a_usb_adapter_stands_in_for_the_chip_that_does_not_work(tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path).live()
    s.wlan(s.usb("1-3", 0x0BDA, 0xC811, "802.11ac NIC", ((0xFF, 0xFF, 0xFF, "rtw_8821cu"),)) / "1-3:1.0", "wlan1")
    assert [(r.name, r.state) for r in probe(s) if r.key == "wifi"] == [("Broadcom BCM4360", NEEDS),
                                                                      ("Realtek 802.11ac NIC", WORKS)]
    assert hardware.about(probe(s), "wifi", True) == "The Wi-Fi works here, and it will once Bombadil is installed."


def test_an_adapter_makes_up_for_a_chip_that_nothing_can_be_done_about(tmp_path):
    s = fake_sys.intel(tmp_path)
    (s.root / "class/net/wlan0").unlink()
    (s.root / "bus/pci/devices/0000:00:14.3").unlink()
    s.pci("04:00.0", 0x14C3, 0x7927, 0x0280)
    s.wlan(s.usb("1-3", 0x0BDA, 0xC811, "802.11ac NIC", ((0xFF, 0xFF, 0xFF, "rtw_8821cu"),)) / "1-3:1.0", "wlan1")
    assert said(s) == "Everything works here."
    s.rfkill("wlan", soft=1)
    assert said(s) == "Everything works but the Wi-Fi, which is switched off: say “turn Wi-Fi on”."
    assert hardware.about(probe(s), "wifi") == "The Wi-Fi is switched off: say “turn Wi-Fi on”."


# -- the other parts --

def test_bluetooth_without_a_driver_and_a_computer_without_bluetooth(tmp_path):
    s = fake_sys.intel(tmp_path)
    (s.root / "class/bluetooth/hci0").unlink()
    assert (one(s, "bluetooth").state, one(s, "bluetooth").text) == (MISSING, "Has no working driver here.")
    assert "bluetooth" not in rows(fake_sys.macbook_bcm4350(tmp_path / "other"))


@pytest.mark.parametrize(("how", "want"), [({"soft": 1}, "Switched off: say “turn Bluetooth on”."),
                                           ({"hard": 1}, "Switched off by a key or switch on the laptop.")])
def test_bluetooth_that_is_unplugged_while_it_is_off(tmp_path, how, want):
    """A ThinkPad's (thinkpad_acpi's tpacpi_bluetooth_sw): the chip is gone from the bus, and only the switch is left."""
    s = fake_sys.macbook_bcm4350(tmp_path)      # (no Bluetooth chip in sight)
    s.rfkill("bluetooth")
    assert "bluetooth" not in rows(s)
    s.rfkill("bluetooth", **how)
    assert (one(s, "bluetooth").state, one(s, "bluetooth").text) == (LIMITED, want)


def test_something_connected_by_bluetooth_is_not_an_adapter(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.cls("bluetooth", "hci0:11")
    assert rows(s) == {}


def test_the_screens_sound_does_not_stand_in_for_the_speakers(tmp_path):
    s = fake_sys.rtx3060(tmp_path)
    for gone in ("card0", "hwC0D0"):
        (s.root / "class/sound" / gone).unlink()    # what is left is the NVIDIA card's HDMI
    assert (one(s, "sound").state, one(s, "sound").text) == (
        MISSING, "Has no working driver here, so the speakers are silent.")


def test_a_touchpad_is_told_from_a_touch_screen_and_a_pen(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.machine("Acme", "Convertible 13", chassis=31)
    s.input("ELAN Touchscreen", fake_sys.TOUCHPAD, "2")
    s.input("Wacom Pen", "e521 10000 0 0 0 0", "1")
    assert one(s, "touchpad").state == MISSING
    s.input("PS/2 Generic Mouse", fake_sys.MOUSE)
    assert one(s, "touchpad").text == "Acts as a plain mouse, without two finger scrolling."
    s.input("SynPS/2 Synaptics TouchPad", fake_sys.TOUCHPAD, "1")
    assert (one(s, "touchpad").name, one(s, "touchpad").state) == ("Synaptics TouchPad", WORKS)


def test_a_mouse_battery_does_not_make_a_laptop(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.cls("power_supply", "hidpp_battery_0", type="Battery", scope="Device")
    assert rows(s) == {}        # and no word about a brightness or a touchpad that a desktop computer does not have


def test_a_camera_on_intels_image_chip(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.pci("00:05.0", 0x8086, 0xA75D, 0x0480, "intel-ipu6")
    s.cls("video4linux", "video0", name="Intel IPU6 ISYS Capture 0")
    s.cls("video4linux", "v4l-subdev3", name="Intel IVSC CSI")
    s.cls("video4linux", "v4l-subdev4", name="ov2740 17-0036")      # a driver for the sensor is no picture yet
    assert (one(s, "camera").state, one(s, "camera").text) == (
        MISSING, "Has no full driver on Linux yet, so use a USB camera.")
    old = fake_sys.Sys(tmp_path / "surface")
    old.pci("00:14.3", 0x8086, 0x9D32, 0x0480, "ipu3-cio2")
    old.cls("video4linux", "video0", name="ipu3-cio2 0")
    old.cls("video4linux", "v4l-subdev4", name="ov5693 2-0036")
    assert one(old, "camera").state == MISSING


def test_a_fingerprint_reader_is_told_from_the_same_makers_touchpad(tmp_path):
    s = fake_sys.intel(tmp_path)
    s.usb("1-8", 0x04F3, 0x2F00, "Touchpad", ((3, 0, 0, "usbhid"),))
    assert "fingerprint" not in rows(s)
    s.usb("1-9", 0x06CB, 0x00FC)
    assert (one(s, "fingerprint").name, one(s, "fingerprint").state) == ("Synaptics fingerprint reader", LIMITED)
    assert said(s) == "Everything works but the fingerprint reader, which Bombadil does not use yet."
    assert hardware.about(probe(s), "fingerprint") == "Bombadil does not use the fingerprint reader yet."


def test_a_disk_behind_intels_raid_mode(tmp_path):
    s = fake_sys.Sys(tmp_path).live()
    s.pci("00:0e.0", 0x8086, 0x9A0B, 0x0104, "vmd")
    stick = s.usb("2-1", 0x0781, 0x5581, "Ultra", ((8, 6, 0x50, "usb-storage"),))
    block = s.write(stick / "2-1:1.0/host0/block/sda", removable=0)
    s.link(block / "device", stick / "2-1:1.0/host0")
    s.link(s.root / "block/sda", block)
    assert one(s, "disk").state == MISSING              # the stick it runs from is not the computer's disk
    assert "AHCI" in one(s, "disk").text


def test_a_wired_port_with_no_driver(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.pci("02:00.0", 0x10EC, 0x8168, 0x0200)
    assert (one(s, "wired").state, one(s, "wired").text) == (MISSING, "Has no driver on Linux yet, so use the Wi-Fi.")


# -- sentences --

def test_one_part_in_a_sentence(tmp_path):
    works, needs, bare = (fake_sys.intel(tmp_path / "a"), fake_sys.macbook_bcm4360(tmp_path / "b").live(),
                          fake_sys.vm(tmp_path / "c"))
    assert hardware.about(probe(works), "wifi") == "The Wi-Fi works here."
    assert hardware.about(probe(works), "bluetooth") == "Bluetooth works here."
    assert hardware.about(probe(works), "wifi", True) == "The Wi-Fi works here, and it will once Bombadil is installed."
    assert hardware.about(probe(needs), "wifi", True) == "The Wi-Fi needs its driver: say install."
    assert hardware.about(probe(bare), "bluetooth") == "This computer has no Bluetooth that Linux can see."
    assert hardware.about(probe(works), "wired") == (
        "This computer has no network port of its own. A cable in a USB adapter or a dock works too.")
    assert hardware.about(probe(works), "sound") == (
        "The sound has its driver here. Play something to hear whether the speakers do too.")
    assert hardware.about([], "wifi") == hardware.line([]) == "I could not read what is in this computer."


def test_the_line_of_a_mac_on_the_stick_is_the_designs(tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path).live()
    s.cls("video4linux", "video0", name="A camera")
    assert said(s) == "Everything works but the Wi-Fi, which needs its driver: say install."


# -- the parts are read safely --

def test_an_empty_machine_has_no_rows(tmp_path):
    assert hardware.probe(tmp_path / "nothing", names=fake_sys.names) == []
    assert hardware.drivers(tmp_path / "nothing", names=fake_sys.names) == []


def test_one_broken_part_does_not_hide_the_others(tmp_path, monkeypatch, capsys):
    def boom(_m, _names):
        raise RuntimeError("odd device")

    monkeypatch.setattr(hardware, "PARTS", (boom, *hardware.PARTS))
    s = fake_sys.vm(tmp_path)

    def no_names(_ask):
        raise RuntimeError("no database")

    assert [r.key for r in hardware.probe(s.root, names=no_names)] == ["graphics", "wired", "disk"]
    assert "odd device" in capsys.readouterr().err


def test_what_a_device_says_about_itself_cannot_redraw_the_terminal(tmp_path):
    s = fake_sys.Sys(tmp_path)
    s.wlan(s.usb("1-1", 0xABCD, 1, "Evil\x1b[2J\tCard") / "1-1:1.0")
    assert one(s, "wifi").name == "Evil [2J Card"
    assert hardware.plain("a\tb\x1b\nc") == "a b c"


def test_a_slow_database_costs_the_names_and_not_the_answer(tmp_path, monkeypatch):
    s = fake_sys.rtx3060(tmp_path)
    slow = tmp_path / "bin/systemd-hwdb"
    slow.parent.mkdir()
    slow.write_text("#!/bin/sh\nexec sleep 1\n")
    slow.chmod(0o755)
    monkeypatch.setenv("PATH", f"{slow.parent}:{os.environ['PATH']}")
    monkeypatch.setattr(hardware, "_KNOWN", {})
    t = time.monotonic()
    got = hardware.probe(s.root)
    assert time.monotonic() - t < 0.8       # 0.3 s on a computer that is doing nothing else
    assert [r.name for r in got][:3] == ["Intel 9a60", "NVIDIA 2560", "Intel 43f0"]
    assert not hardware._KNOWN              # so the next question asks again


def test_the_database_is_asked_once(tmp_path, monkeypatch):
    s = fake_sys.rtx3060(tmp_path)
    asked = tmp_path / "asked"
    fake = tmp_path / "bin/systemd-hwdb"
    fake.parent.mkdir()
    fake.write_text(f'#!/bin/sh\necho "$2" >>{asked}\n[ "$2" = pci:v000010DEd00002560 ] && '
                    'echo "ID_MODEL_FROM_DATABASE=GA106M [GeForce RTX 3060 Mobile / Max-Q]"\nexit 0\n')
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    monkeypatch.setattr(hardware, "_KNOWN", {})
    for _ in range(2):
        assert hardware.drivers(s.root) == [("nvidia", "GeForce RTX 3060", "NVIDIA's open driver")]
    assert asked.read_text().split() == ["pci:v000010DEd00002560"]


# -- the command --

def run(s: fake_sys.Sys | None, *args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "bombadil.hardware", *args], capture_output=True, text=True,
                          check=False, env={"PATH": "/nowhere", "PYTHONPATH": str(SRC),
                                            **({"BOMBADIL_SYS": str(s.root)} if s else {}), **env})


def test_the_installer_reads_the_drivers_with_tabs(tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path)
    s.pci("01:00.0", 0x10DE, 0x2560, 0x0302, "nouveau")
    r = run(s, "--drivers")
    assert (r.returncode, r.stderr) == (0, "")
    assert r.stdout == ("nvidia\tNVIDIA 2560\tNVIDIA's open driver\n"
                        "broadcom\tBCM4360\tBroadcom's own Wi-Fi driver\n")
    r = run(fake_sys.intel(tmp_path / "other"), "--drivers")
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


def test_a_person_who_knows_better(tmp_path):
    s = fake_sys.rtx3060(tmp_path)
    assert run(s, "--drivers", BOMBADIL_DRIVERS="none").stdout == ""
    assert run(s, "--drivers", BOMBADIL_DRIVERS="broadcom").stdout == (
        "broadcom\tBroadcom Wi-Fi\tBroadcom's own Wi-Fi driver\n")
    both = run(s, "--drivers", BOMBADIL_DRIVERS="broadcom nvidia").stdout.splitlines()
    assert [line.split("\t")[0] for line in both] == ["nvidia", "broadcom"]
    assert run(s, "--drivers", BOMBADIL_DRIVERS="").stdout.startswith("nvidia\t")      # empty is not an answer


def test_the_rows_for_a_person_and_for_a_program(tmp_path):
    s = fake_sys.gtx1060(tmp_path)
    r = run(s)
    assert r.returncode == 0
    assert "Wi-Fi" in r.stdout and "Works with the open driver" not in r.stdout.splitlines()[0]
    assert r.stdout.splitlines()[-1].startswith("Everything works but the NVIDIA 1c20")
    got = json.loads(run(None, "--json", "--sys", str(s.root)).stdout)
    assert got["model"] == "GE62VR 6RF"
    assert got["line"].startswith("Everything works but")
    assert got["rows"][1] == {"key": "graphics", "name": "NVIDIA 1c20", "state": "limited",
                              "text": "The desktop runs on the Intel chip, and this one works with the open driver, at "
                                      "a low speed."}
