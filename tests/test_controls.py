"""What the quick settings read and set (src/bombadil/controls.py), with stand-ins for every program."""

import json
import subprocess
from pathlib import Path

import fake_sys
import pytest

from bombadil import controls, launcher


class Ran:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class Programs:
    """Answers by the start of the command line (the longest that fits), and keeps what was run and given."""

    def __init__(self, **answers):
        self.answers = {}
        self.ran, self.given = [], []

    def say(self, start: str, stdout="", code=0, stderr=""):
        self.answers[start] = Ran(code, stdout, stderr)

    def __call__(self, argv, timeout=3.0, input=None):
        line = " ".join(argv)
        self.ran.append(line)
        self.given.append(input)
        for start in sorted(self.answers, key=len, reverse=True):
            if line.startswith(start):
                return self.answers[start]
        return Ran(1)


@pytest.fixture
def laptop(tmp_path, monkeypatch):
    s = fake_sys.intel(tmp_path / "laptop")
    s.cls("power_supply", "AC", type="Mains", online=1)
    s.write(s.root / "class/power_supply/BAT0", capacity=81, status="Charging", energy_now=40_000_000,
            energy_full=50_000_000, power_now=15_000_000)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    monkeypatch.setenv("BOMBADIL_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("BOMBADIL_STATE", str(tmp_path / "state"))
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setattr(controls, "LID_FILE", str(tmp_path / "logind.conf.d" / "70-bombadil-lid.conf"))
    return s


def machine(programs=None, missing=()):
    return controls.Controls(runner=programs or Programs(), which=lambda name: None if name in missing else f"/usr/bin/{name}")


def networking(p: Programs, radio="enabled", state="connected", connection="Acme: Office"):
    escaped = connection.replace("\\", "\\\\").replace(":", "\\:")
    p.say("nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device status",
          f"enp3s0:ethernet:unavailable:\nwlan0:wifi:{state}:{escaped}\nlo:loopback:connected (externally):lo\n")
    p.say("nmcli -t -f WIFI radio", radio + "\n")
    p.say("nmcli -t -f NAME,UUID,TYPE connection show",
          f"{escaped}:u-office:802-11-wireless\nWired connection 1:u-wire:802-3-ethernet\n")


# -- reading -----------------------------------------------------------------------------------------------------------

def test_the_quick_part_is_what_the_machine_says(laptop):
    p = Programs()
    networking(p)
    p.say("wpctl get-volume @DEFAULT_AUDIO_SINK@", "Volume: 0.40 [MUTED]\n")
    p.say("bluetoothctl show", "Controller 00:11\n\tPowered: yes\n")
    p.say("bluetoothctl devices Connected", "Device AA:BB:CC:DD:EE:FF MX Keys\n")
    p.say("powerprofilesctl get", "balanced\n")
    p.say("powerprofilesctl list", "  performance:\n    Driver: x\n* balanced:\n  power-saver:\n")
    got = machine(p).read("quick")
    assert got["wifi"] == {"available": True, "device": "wlan0", "on": True, "hard": False, "connected": "Acme: Office",
                           "connecting": False, "wired": False}
    assert got["bluetooth"] == {"available": True, "on": True, "hard": False, "connected": ["MX Keys"]}
    assert got["volume"] == {"available": True, "value": 40, "muted": True}
    assert got["brightness"]["available"] and 1 <= got["brightness"]["value"] <= 100
    assert got["battery"] == {"present": True, "percent": 81, "plugged": True, "text": "Charging, full in about 40 min"}
    assert got["profile"] == {"available": True, "value": "balanced",
                              "choices": ["power-saver", "balanced", "performance"]}
    assert got["updates"] == ""
    assert not any(r.startswith("pw-dump") or "wifi list" in r for r in p.ran)     # only what the part shows


def test_a_part_that_is_not_there_says_why_and_is_never_an_error(tmp_path, monkeypatch):
    monkeypatch.setenv("BOMBADIL_SYS", str(fake_sys.vm(tmp_path / "vm").root))
    monkeypatch.setenv("BOMBADIL_STATE", str(tmp_path / "state"))
    c = machine(missing=("nmcli", "wpctl", "pw-dump", "hyprctl", "powerprofilesctl", "bluetoothctl"))
    got = c.read("quick")
    assert got["wifi"] == {"available": False, "why": "Wi-Fi settings need NetworkManager, which is not installed."}
    assert got["bluetooth"] == {"available": False, "why": "This computer has no Bluetooth."}
    assert got["volume"] == {"available": False, "why": "No sound output found."}
    assert got["brightness"]["available"] is False and got["profile"]["available"] is False
    assert got["battery"]["present"] is False and got["battery"]["plugged"] is True
    assert c.read("sound") == {"volume": got["volume"], "mic": {"available": False, "why": "No microphone found."},
                               "sinks": [], "sources": [], "section": "sound"}
    assert c.read("display")["screens"] == []
    assert c.read("power")["lid"]["available"] is False


def test_networks_are_one_row_a_name_the_one_in_use_and_the_kept_first(laptop):
    p = Programs()
    networking(p, connection="Acme Office")
    p.say("nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list", "\n".join([
        " :Cafe:40:WPA2", "*:Acme Office:50:WPA2", " :Acme Office:90:WPA2", " :Open one:88:", " ::70:WPA2",
        " :Campus:30:WPA2 802.1X", " :A\\:B:10:--"]) + "\n")
    rows = machine(p).read("wifi")["wifi"]["networks"]
    assert [r["ssid"] for r in rows] == ["Acme Office", "Open one", "Cafe", "Campus", "A:B"]
    assert rows[0] == {"ssid": "Acme Office", "signal": 50, "secure": True, "enterprise": False, "active": True,
                       "known": True}
    assert rows[1]["secure"] is False and rows[3]["enterprise"] is True and rows[4]["secure"] is False
    assert any("--rescan auto" in r for r in p.ran)
    machine(p).read("wifi", scan=True)
    assert any("--rescan yes" in r for r in p.ran)


@pytest.mark.parametrize("security", ["OWE", "OWE-TM"])
def test_a_network_encrypted_with_no_password_is_not_asked_for_one(laptop, security):
    p = Programs()
    p.say("nmcli -t -f NAME,UUID,TYPE connection show", "")
    p.say("nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list", f" :Airport:40:{security}\n")
    p.say("nmcli -w 30 device wifi connect Airport", "")
    c = machine(p)
    assert c.networks()[0]["secure"] is False
    assert c.connect("Airport") == (True, "", False)


def test_a_radio_that_is_off_has_no_list(laptop):
    p = Programs()
    networking(p, radio="disabled", state="unavailable", connection="")
    got = machine(p).read("wifi")["wifi"]
    assert got["on"] is False and got["networks"] == [] and got["connected"] == ""
    assert not any("wifi list" in r for r in p.ran)


def test_the_devices_are_the_speakers_and_microphones_with_the_one_in_use(laptop):
    dump = [
        {"id": 50, "type": "PipeWire:Interface:Node", "info": {"props": {"media.class": "Audio/Sink",
         "node.name": "alsa.speakers", "node.description": "Speakers"}}},
        {"id": 61, "type": "PipeWire:Interface:Node", "info": {"props": {"media.class": "Audio/Sink",
         "node.name": "bt.headset", "node.nick": "Headset"}}},
        {"id": 51, "type": "PipeWire:Interface:Node", "info": {"props": {"media.class": "Audio/Source",
         "node.name": "alsa.mic", "node.description": "Built-in microphone"}}},
        {"id": 70, "type": "PipeWire:Interface:Node", "info": {"props": {"media.class": "Stream/Output/Audio"}}},
        {"id": 30, "type": "PipeWire:Interface:Metadata", "metadata": [
            {"key": "default.audio.sink", "value": {"name": "bt.headset"}},
            {"key": "default.audio.source", "value": {"name": "alsa.mic"}}]}]
    p = Programs()
    p.say("pw-dump", json.dumps(dump))
    got = machine(p).devices()
    assert got["sinks"] == [{"id": 50, "name": "Speakers", "default": False}, {"id": 61, "name": "Headset", "default": True}]
    assert got["sources"] == [{"id": 51, "name": "Built-in microphone", "default": True}]
    p.say("pw-dump", "not json")
    assert machine(p).devices() == {"sinks": [], "sources": []}


def test_the_screens_and_the_scales_a_screen_can_be_drawn_at(laptop):
    p = Programs()
    p.say("hyprctl -j monitors all", json.dumps([
        {"name": "DP-3", "model": "ACME 4K", "width": 1920, "height": 1080, "refreshRate": 59.99, "scale": 1.0, "x": 1440,
         "y": 0, "disabled": False},
        {"name": "eDP-1", "width": 2880, "height": 1800, "refreshRate": 90, "scale": 1.5, "x": 0, "y": 0},
        {"name": "HEADLESS-2", "width": 1920, "height": 1080}]))
    got = machine(p).screens()
    assert [s["name"] for s in got] == ["eDP-1", "DP-3"]
    assert got[0]["title"] == "Built-in screen" and got[0]["mode"] == "2880 × 1800" and got[0]["hz"] == 90
    assert got[0]["scales"] == [1.0, 1.25, 1.5, 1.6, 2.0] and got[0]["scale"] == 1.5
    assert got[1]["title"] == "ACME 4K" and got[1]["scales"] == [1.0, 1.25, 1.5]
    assert controls.Controls.scales(3840, 2160, 1.5) == [1.0, 1.25, 1.5, 1.6, 2.0]
    assert controls.Controls.scales(1366, 768, 1.175) == [1.0, 1.175]     # (what Hyprland chose stays listed)


@pytest.mark.parametrize("value, lid", [('s "ignore"', "awake"), ('s "suspend"', "sleep"), ('s "lock"', "awake"),
                                        ('s "poweroff"', "other"), ("", "")])
def test_what_a_closed_lid_does_is_asked_of_logind(laptop, value, lid):
    p = Programs()
    p.say("busctl get-property", value + "\n", code=0 if value else 1)
    assert machine(p).lid() == {"available": True, "plugged": lid, "battery": lid}


# -- setting -----------------------------------------------------------------------------------------------------------

def test_sound_and_brightness(laptop):
    p = Programs()
    p.say("wpctl", "Volume: 0.40\n")
    c = machine(p)
    assert c.set("volume", 55) == (True, "")
    assert p.ran[-2:] == ["wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 55%", "wpctl set-mute @DEFAULT_AUDIO_SINK@ 0"]
    assert c.set("volume", "0") == (True, "") and p.ran[-1].endswith(" 0%")          # turning it down does not unmute
    assert c.set("mute", "on")[0] and p.ran[-1] == "wpctl set-mute @DEFAULT_AUDIO_SINK@ 1"
    assert c.set("mic-mute", False)[0] and p.ran[-1] == "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ 0"
    assert c.set("mic-volume", "80%")[0] and p.ran[-1] == "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SOURCE@ 80%"


@pytest.mark.parametrize("key, value", [("volume", "loud"), ("volume", 101), ("volume", -1), ("volume", float("nan")),
                                        ("mute", "maybe"), ("brightness", "x"), ("power-mode", "turbo"),
                                        ("idle-sleep", 5), ("idle-sleep", "soon"), ("lid-plugged", "off"),
                                        ("no-such-thing", 1)])
def test_what_is_not_a_setting_or_a_value_of_one_runs_nothing(laptop, key, value):
    p = Programs()
    ok, why = machine(p).set(key, value)
    assert not ok and why and not any(r.startswith(("sudo", "nmcli radio", "powerprofilesctl set")) for r in p.ran)
    assert not any("set-volume" in r or "set-mute" in r or r.startswith("brightnessctl") for r in p.ran)


def test_a_light_set_reads_back_as_what_was_asked(laptop):
    light = laptop.root / "class/backlight/backlight0/brightness"
    p = Programs()

    def run(argv, timeout=3.0, input=None):
        if argv[0] == "brightnessctl":
            light.write_text(argv[-1] + "\n")
            return Ran(0)
        return Ran(1)

    c = controls.Controls(runner=run, which=lambda n: n)
    for percent in (1, 10, 25, 50, 75, 90, 100):
        assert c.set("brightness", percent) == (True, "")
        assert abs(c.brightness()["value"] - percent) <= 1, percent
    assert c.set("brightness", 0)[0] and int(light.read_text()) >= launcher._darkest(1000)    # never off


def test_wifi_and_bluetooth_switch_and_a_switch_on_the_computer_wins(laptop):
    p = Programs()
    p.say("nmcli radio wifi", "")
    p.say("bluetoothctl power", "")
    c = machine(p)
    assert c.set("wifi", False)[0] and p.ran[-1] == "nmcli radio wifi off"
    assert c.set("bluetooth", True)[0] and p.ran[-1] == "bluetoothctl power on"
    for old in (laptop.root / "class/rfkill").iterdir():
        old.unlink()
    laptop.rfkill("wlan", hard=1)
    laptop.rfkill("bluetooth", hard=1)
    p.ran.clear()
    assert c.set("wifi", True) == (False, "A key or a switch on the computer keeps the Wi-Fi off.")
    assert c.set("bluetooth", True) == (False, "A key or a switch on the computer keeps the Bluetooth off.")
    assert p.ran == []


def test_a_new_network_gets_its_password_on_the_input_and_nowhere_else(laptop):
    p = Programs()
    p.say("nmcli -t -f NAME,UUID,TYPE connection show", "")
    p.say("nmcli -w 30 --ask device wifi connect Cafe", "")
    assert machine(p).connect("Cafe", "long-enough-secret") == (True, "", False)
    assert p.ran[-1] == "nmcli -w 30 --ask device wifi connect Cafe" and p.given[-1] == "long-enough-secret\n"
    assert not any("long-enough-secret" in r for r in p.ran)


def test_a_password_that_fails_leaves_nothing_behind(laptop):
    saved = []
    p = Programs()

    def run(argv, timeout=3.0, input=None):
        line = " ".join(argv)
        p.ran.append(line)
        if line.startswith("nmcli -t -f NAME,UUID,TYPE connection show"):
            return Ran(0, "".join(f"Cafe:{u}:802-11-wireless\n" for u in saved))
        if "device wifi connect" in line:
            saved.append("u-new")                  # nmcli keeps what it tried
            return Ran(4, "", "Error: Connection activation failed: Secrets were required, but not provided.\n")
        if line.startswith("nmcli connection delete uuid"):
            saved.remove(argv[-1])
        return Ran(0)

    got = controls.Controls(runner=run, which=lambda n: n).connect("Cafe", "wrong-password")
    assert got == (False, "That password did not work.", True)
    assert "nmcli connection delete uuid u-new" in p.ran and saved == []


ASKS = ("Passwords or encryption keys are required to access the wireless network 'Cafe'.\n"
        "Password (802-11-wireless-security.psk): ")
UP_WITH = "nmcli -w 45 connection up uuid u-old passwd-file /dev/stdin"


@pytest.mark.parametrize("times, why, need", [(1, "Could not connect to Cafe.", False),
                                              (2, "That password did not work.", True),
                                              (3, "That password did not work.", True)])
def test_a_wrong_password_shows_as_the_question_asked_twice(laptop, times, why, need):
    p = Programs()      # nmcli finds its input at an end the second time: it exits 1 and says nothing of why
    p.say("nmcli -t -f NAME,UUID,TYPE connection show", "")
    p.say("nmcli -w 30 --ask device wifi connect Cafe", ASKS * times, code=1)
    assert machine(p).connect("Cafe", "wrong-password") == (False, why, need)


def kept(p: Programs, key_mgmt="wpa-psk"):
    p.say("nmcli -t -f NAME,UUID,TYPE connection show", "Cafe:u-old:802-11-wireless\n")
    p.say("nmcli -g 802-11-wireless-security.key-mgmt connection show uuid u-old", key_mgmt + "\n")


def test_a_kept_network_is_brought_up_and_a_new_password_is_given_to_its_profile(laptop):
    p = Programs()
    kept(p)
    p.say("nmcli -w 30 connection up uuid u-old", "")
    c = machine(p)
    assert c.connect("Cafe") == (True, "", False) and p.ran[-1] == "nmcli -w 30 connection up uuid u-old"
    p.say(UP_WITH, ASKS)                        # asked once is what a right password gets
    assert c.connect("Cafe", "a-new-password") == (True, "", False)
    assert p.ran[-1] == UP_WITH and p.given[-1] == "802-11-wireless-security.psk:a-new-password\n"
    assert not any("a-new-password" in r or "delete" in r or "wifi connect" in r for r in p.ran)


@pytest.mark.parametrize("answer, why, need", [
    (Ran(4, "", "Error: Connection activation failed: Secrets were required, but not provided.\n"),
     "That password did not work.", True),
    (Ran(3, ASKS * 2, "Error: Timeout expired (45 seconds)\n"), "That password did not work.", True),
    (Ran(3, ASKS, "Error: Timeout expired (45 seconds)\n"),
     "Could not connect to Cafe: check the password and try again.", True),
    (None, "Could not connect to Cafe: check the password and try again.", True),       # (nmcli did not come back)
    (Ran(4, "", "Error: Connection activation failed: The base network connection was interrupted.\n"),
     "Could not connect to Cafe.", False)])
def test_a_new_password_that_fails_leaves_the_kept_network_as_it_was(laptop, answer, why, need):
    p = Programs()
    kept(p)
    p.answers[UP_WITH] = answer
    assert machine(p).connect("Cafe", "a-new-password") == (False, why, need)
    assert not any("delete" in r or "wifi connect" in r for r in p.ran)


@pytest.mark.parametrize("password, line", [
    ("back\\slash-pass", "back\\\\slash-pass"),
    ("  two words ", "\\040\\040two\\040words\\040"),
    ("\ttabbed-pass\\", "\\011tabbed-pass\\\\"),
    ("colon:and=and#1", "colon:and=and#1")])
def test_a_password_is_written_as_nmclis_password_file_reads_it_back(laptop, password, line):
    p = Programs()      # (it drops blanks at the ends and reads backslash escapes)
    kept(p)
    p.say(UP_WITH, "")
    assert machine(p).connect("Cafe", password)[0]
    assert p.given[-1] == f"802-11-wireless-security.psk:{line}\n"


WEP_ANEW = "nmcli -w 30 --ask device wifi connect Cafe name Cafe (new key)"


def wep_kept(answer: Ran, also=()):
    """A kept WEP network, and a NetworkManager that keeps whatever it tries to join."""
    saved = {"u-old": "Cafe", **{f"u-{i}": name for i, name in enumerate(also)}}
    p = Programs()
    kept(p, "none")

    def run(argv, timeout=3.0, input=None):
        p(argv, timeout, input)
        line = " ".join(argv)
        if line.startswith("nmcli -t -f NAME,UUID,TYPE connection show"):
            return Ran(0, "".join(f"{name}:{u}:802-11-wireless\n" for u, name in saved.items()))
        if "device wifi connect" in line:
            saved["u-new"] = argv[-1]
            return answer
        if line.startswith("nmcli connection delete uuid"):
            del saved[argv[-1]]
        elif line.startswith("nmcli connection modify uuid"):
            saved[argv[4]] = argv[-1]
        elif line.startswith("nmcli -g"):
            return p.answers["nmcli -g 802-11-wireless-security.key-mgmt connection show uuid u-old"]
        elif "connection up" in line:
            return answer
        return Ran(0)

    return controls.Controls(runner=run, which=lambda n: n), p, saved


def test_a_new_wep_key_replaces_the_kept_network_once_it_is_up(laptop):
    c, p, saved = wep_kept(Ran(0))       # (NetworkManager would not ask for a key it has stored: none is handed to it)
    assert c.connect("Cafe", "thirteen-char") == (True, "", False)
    assert saved == {"u-new": "Cafe"}
    assert p.given[p.ran.index(WEP_ANEW)] == "thirteen-char\n"
    assert p.ran.index(WEP_ANEW) < p.ran.index("nmcli connection delete uuid u-old")
    assert not any("thirteen-char" in r or "connection up" in r for r in p.ran)


CHECK = "Could not connect to Cafe: check the password and try again."
NO_ADDRESS = ("Error: Connection activation failed: IP configuration could not be reserved (no available address, "
              "timeout, etc.)\n")


@pytest.mark.parametrize("answer, why, need", [
    (Ran(4, "", NO_ADDRESS), CHECK, True),
    (Ran(3, "", "Error: Timeout expired (30 seconds)\n"), CHECK, True),
    (None, CHECK, True),
    (Ran(1, ASKS * 2), "That password did not work.", True),
    (Ran(10, "", "Error: No network with SSID 'Cafe' found.\n"), "Cafe is not in range any more.", False)])
def test_a_new_wep_key_that_fails_leaves_the_kept_network_as_it_was(laptop, answer, why, need):
    c, _, saved = wep_kept(answer)
    assert c.connect("Cafe", "thirteen-char") == (False, why, need)
    assert saved == {"u-old": "Cafe"}


def test_a_network_of_the_persons_with_the_name_a_new_key_is_tried_under_is_left_alone(laptop):
    c, p, saved = wep_kept(Ran(4, "", NO_ADDRESS), also=["Cafe (new key)"])
    c.connect("Cafe", "thirteen-char")
    assert f"{WEP_ANEW} +" in p.ran and saved == {"u-old": "Cafe", "u-0": "Cafe (new key)"}


@pytest.mark.parametrize("answer", [Ran(4, "", NO_ADDRESS), Ran(3, "", "Error: Timeout expired (30 seconds)\n")])
def test_a_kept_wep_network_whose_key_no_longer_works_asks_for_it(laptop, answer):
    c, p, saved = wep_kept(answer)
    assert c.connect("Cafe") == (False, CHECK, True)
    assert saved == {"u-old": "Cafe"}
    p = Programs()      # with WPA a wait that ran out, with no password given, says nothing of the password
    kept(p)
    p.answers["nmcli -w 30 connection up uuid u-old"] = answer
    assert machine(p).connect("Cafe") == (False, "Could not connect to Cafe.", False)


@pytest.mark.parametrize("key_mgmt", ["wpa-eap", "wpa-eap-suite-b-192", "ieee8021x"])
def test_a_kept_network_with_a_name_and_a_password_is_left_to_the_wifi_settings(laptop, key_mgmt):
    said = (False, "This network signs in with a name and a password: use the Wi-Fi settings.", False)
    p = Programs()
    kept(p, key_mgmt)
    p.say("nmcli -w 30 connection up uuid u-old", "", code=4, stderr="Error: Secrets were required, but not provided.")
    c = machine(p)
    assert c.connect("Cafe", "a-new-password") == said
    assert not any("connection up" in r or "delete" in r for r in p.ran) and not any(p.given)
    assert c.connect("Cafe") == said
    assert not any("delete" in r for r in p.ran)


def test_with_no_word_of_what_is_kept_nothing_is_joined_or_cleared_away(laptop):
    p = Programs()
    assert machine(p).connect("Cafe", "a-new-password") == (False, "NetworkManager does not answer.", False)
    assert p.ran == ["nmcli -t -f NAME,UUID,TYPE connection show"]


def test_a_network_that_needs_a_password_or_a_sign_in_is_not_tried_without(laptop):
    p = Programs()
    p.say("nmcli -t -f NAME,UUID,TYPE connection show", "")
    p.say("nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY device wifi list", " :Cafe:40:WPA2\n :Campus:30:WPA2 802.1X\n")
    c = machine(p)
    assert c.connect("Cafe") == (False, "This network needs its password.", True)
    ok, why, need = c.connect("Campus")
    assert not ok and "Wi-Fi settings" in why and not need
    assert not any("wifi connect" in r for r in p.ran)


@pytest.mark.parametrize("ssid, password", [("", None), ("x" * 33, None), ("a\nb", None), ("Cafe", "short"),
                                            ("Cafe", "x" * 65), ("Cafe", "line\nbreak-password")])
def test_a_name_or_a_password_that_cannot_be_is_refused(laptop, ssid, password):
    p = Programs()
    ok, why, _need = machine(p).connect(ssid, password)
    assert not ok and why and p.ran == []


def test_disconnecting_and_forgetting(laptop):
    p = Programs()
    networking(p, connection="Acme Office")
    p.say("nmcli device disconnect wlan0", "")
    p.say("nmcli connection delete uuid u-office", "")
    c = machine(p)
    assert c.disconnect() == (True, "")
    assert c.forget("Acme Office") == (True, "") and p.ran[-1] == "nmcli connection delete uuid u-office"
    assert c.forget("Elsewhere") == (False, "That network is not kept here.")


def test_a_speaker_is_chosen_only_from_the_ones_that_are_there(laptop):
    p = Programs()
    p.say("pw-dump", json.dumps([{"id": 50, "type": "PipeWire:Interface:Node",
                                  "info": {"props": {"media.class": "Audio/Sink", "node.name": "a"}}}]))
    p.say("wpctl set-default", "")
    c = machine(p)
    assert c.set("output", "50") == (True, "") and p.ran[-1] == "wpctl set-default 50"
    assert c.set("output", 61) == (False, "That device is not there any more.")
    assert c.set("input", 50) == (False, "That device is not there any more.")


def logind(**others):
    """logind with what other files say, and over them the card's own file once it is told to reload."""
    p = Programs()
    others = {"HandleLidSwitch": "suspend", "HandleLidSwitchExternalPower": "ignore", **others}
    state = dict(others)

    def run(argv, timeout=3.0, input=None):
        p.ran.append(" ".join(argv))
        p.given.append(input)
        if argv[0] == "busctl":
            return Ran(0, f's "{state[argv[-1]]}"\n')
        if argv[:3] == ["sudo", "-n", "mkdir"]:
            Path(argv[-1]).mkdir(parents=True, exist_ok=True)
        elif argv[:3] == ["sudo", "-n", "tee"]:
            Path(argv[3]).write_text(input)
        elif "reload" in argv:
            state.update(others)
            state.update(written())
        return Ran(0)

    return p, controls.Controls(runner=run, which=lambda n: n)


def written() -> dict:
    file = Path(controls.LID_FILE)
    lines = file.read_text().splitlines() if file.exists() else []
    return dict(ln.split("=", 1) for ln in lines if "=" in ln and not ln.startswith("#"))


def test_what_the_lid_does_is_written_where_logind_reads_it_one_side_at_a_time(laptop):
    p, c = logind()
    assert c.set("lid-battery", "awake") == (True, "")
    assert written() == {"HandleLidSwitch": "ignore"}           # the other side is not the person's choice
    assert Path(controls.LID_FILE).read_text().startswith("# Written by Bombadil's settings card")
    assert "sudo -n systemctl reload systemd-logind" in p.ran
    assert c.lid() == {"available": True, "plugged": "awake", "battery": "awake"}
    assert c.set("lid-plugged", "sleep") == (True, "")
    assert written() == {"HandleLidSwitch": "ignore", "HandleLidSwitchExternalPower": "suspend"}
    assert c.set("lid-battery", "sleep") == (True, "")          # Bombadil's own again: written all the same
    assert written() == {"HandleLidSwitch": "suspend", "HandleLidSwitchExternalPower": "suspend"}
    assert not any(r.startswith("sudo -n rm") for r in p.ran)


def test_the_other_side_of_the_lid_stays_as_the_persons_own_file_or_hand_has_it(laptop):
    _p, c = logind(HandleLidSwitchExternalPower="hibernate")    # another file of the person's
    assert c.set("lid-battery", "awake") == (True, "")
    assert written() == {"HandleLidSwitch": "ignore"} and c.lid()["plugged"] == "sleep"
    Path(controls.LID_FILE).write_text("[Login]\nHandleLidSwitchExternalPower = lock\n")    # changed by hand
    assert c.set("lid-battery", "sleep") == (True, "")
    assert written() == {"HandleLidSwitchExternalPower": "lock", "HandleLidSwitch": "suspend"}


def test_bombadils_own_choice_can_be_made_over_an_earlier_file(laptop):
    _p, c = logind(HandleLidSwitch="ignore")
    assert c.lid()["battery"] == "awake"
    assert c.set("lid-battery", "sleep") == (True, "")
    assert written() == {"HandleLidSwitch": "suspend"} and c.lid()["battery"] == "sleep"


def test_a_lid_file_that_only_root_can_read_is_read_with_sudo(laptop, monkeypatch):
    def closed(self, *a, **k):
        raise PermissionError(13, "Permission denied")

    p = Programs()
    p.say("busctl get-property", 's "ignore"\n')
    p.say("sudo", "")
    p.say(f"sudo -n cat {controls.LID_FILE}", "[Login]\nHandleLidSwitchExternalPower=suspend\n")
    monkeypatch.setattr(Path, "read_text", closed)
    machine(p).set("lid-battery", "awake")
    tee = p.ran.index(f"sudo -n tee {controls.LID_FILE}")
    assert p.given[tee].endswith("[Login]\nHandleLidSwitchExternalPower=suspend\nHandleLidSwitch=ignore\n")


def test_another_file_that_wins_is_said_so(laptop):
    p = Programs()
    p.say("busctl get-property", 's "suspend"\n')
    p.say("sudo", "")
    ok, why = machine(p).set("lid-plugged", "awake")
    assert (ok, why) == (False, "Another file in /etc/systemd/logind.conf.d says otherwise.")


def test_a_lid_that_needs_a_password_to_change_says_so(laptop):
    p = Programs()
    p.say("busctl get-property", 's "ignore"\n')
    ok, why = machine(p).set("lid-battery", "awake")
    assert not ok and "password" in why


def test_when_to_sleep_unused_is_kept_and_the_idle_watch_started_again(laptop):
    p = Programs()
    p.say("systemctl --user try-restart", "")
    c = machine(p)
    assert c.idle() == {"minutes": 20, "choices": [10, 20, 60, 0]}
    assert c.set("idle-sleep", 10) == (True, "")
    assert c.idle()["minutes"] == 10 and p.ran[-1] == "systemctl --user try-restart bombadil-idle.service"
    assert c.set("idle-sleep", "never") == (True, "") and c.idle()["minutes"] == 0
    p.say("systemctl --user try-restart", "", code=1)
    assert c.set("idle-sleep", 60) == (False, "It is kept, and counts from the next sign-in.")
    assert c.idle()["minutes"] == 60


def test_a_screen_size_is_set_now_and_kept_for_the_next_start(laptop):
    p = Programs()
    p.say("hyprctl -j monitors all", json.dumps([{"name": "eDP-1", "width": 2880, "height": 1800, "scale": 1.5}]))
    p.say("hyprctl -r eval", "")
    c = machine(p)
    assert c.set("scale", "1.25", "eDP-1") == (True, "")
    assert p.ran[-1] == 'hyprctl -r eval hl.monitor({ output = "eDP-1", scale = 1.25 })'     # not its mode or place
    assert controls.screen_scales() == {"eDP-1": 1.25}
    assert c.set("scale", 2, "eDP-1")[0] and controls.screen_scales() == {"eDP-1": 2.0}
    header = controls.screens_file().read_text().split("return", 1)[0]
    assert "edits by hand are not kept" in header and "hyprland.lua" in header
    assert all(line.startswith("--") for line in header.splitlines())
    lupa = pytest.importorskip("lupa.lua54")
    assert dict(lupa.LuaRuntime().execute(controls.screens_file().read_text())) == {"eDP-1": 2}


@pytest.mark.parametrize("screen, scale", [("eDP-2", 1), ("eDP-1", 1.75), ("eDP-1", "big"), ('e"}) os.exit(', 1), ("", 1)])
def test_a_screen_or_a_size_that_is_not_there_changes_nothing(laptop, screen, scale):
    p = Programs()
    p.say("hyprctl -j monitors all", json.dumps([{"name": "eDP-1", "width": 2880, "height": 1800, "scale": 1.5}]))
    ok, why = machine(p).set("scale", scale, screen)
    assert not ok and why and not any("eval" in r for r in p.ran) and not controls.screens_file().exists()


def test_a_program_that_does_not_answer_in_time_is_not_waited_for_for_ever():
    assert controls._run(["sleep", "5"], timeout=0.2) is None
    assert controls._run(["no-such-program-at-all"]) is None
    done = controls._run(["cat", "/dev/stdin"], timeout=5, input="said\n")     # (as nmcli reads its passwd-file)
    assert isinstance(done, subprocess.CompletedProcess) and done.stdout == "said\n"
    assert Path("/dev/null").exists()
