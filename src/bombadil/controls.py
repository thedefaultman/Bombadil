"""The quick settings: sound, Wi-Fi, Bluetooth, the screens' light and scale, power, the lid and sleep, read and set
with the machine's own programs (wpctl, nmcli, bluetoothctl, brightnessctl, hyprctl, powerprofilesctl, logind). The card
above the pill shows them (shell/SettingsCard.qml, through agentd), and `bombadil settings` gives the same ones to a
terminal and to the agent. No model is asked, so they work with no network.

Every read fails soft: a tool or a part that is not there is one plain sentence in place of its controls, never an error.
Nothing runs unless somebody asks, and the card asks only while it is up (docs/IDLE-COST.md). A Wi-Fi password is given
to nmcli on its input, never as an argument (which every program can read), and is never logged or said back.

What a person chooses here is kept where the thing that acts on it reads it:
  a screen's scale          ~/.config/bombadil/screens.lua, which share/hypr/bombadil.lua reads at every load
  when to sleep unused      ~/.config/bombadil/idle.conf, which usr/bin/bombadil-idle turns into hypridle's steps
  what a closed lid does    /etc/systemd/logind.conf.d/70-bombadil-lid.conf, written with sudo, then logind reloads
Sound, Wi-Fi, Bluetooth, brightness and the power mode are kept by their own services.
"""

import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import awake, hardware, paths, updates
from .launcher import POWER_TITLES, _backlight, _batteries, _brightness_of, _darkest, _read, _time_left
from .updates import card as update_card

SECTIONS = ("quick", "wifi", "sound", "display", "power")
SINK, SOURCE = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
NMCLI_WAIT = 30             # seconds nmcli waits for a network to come up
PASSWORD_WAIT = 45          # and for a kept one given a new password: it is asked for only after the old one has failed
NMCLI_TIMED_OUT = 3         # nmcli's exit code when that wait ran out
ASKED = "Passwords or encryption keys are required"    # what nmcli prints each time NetworkManager asks for one
SCAN_SECONDS = 15.0         # a scan of the air, at the longest
# Hyprland draws a screen at these; only those that give whole pixels are offered, and never smaller than a 720-line one.
SCALES = (1.0, 1.25, 1.5, 1.6, 1.75, 2.0)
LEAST_LINES = 720
IDLE_CHOICES = (10, 20, 60, 0)      # minutes before an unused laptop on battery sleeps; 0 is never
IDLE_DEFAULT = 20                   # what share/lock/hypridle.conf has
LID_FILE = "/etc/systemd/logind.conf.d/70-bombadil-lid.conf"
# What logind does at a closed lid: what keeps it awake, and what sleeps. logind's own defaults, and ours, are
# usr/lib/systemd/logind.conf.d/50-bombadil.conf.
LID_AWAKE = ("ignore", "lock")
LID_SLEEP = ("suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate", "sleep")
LID_KEYS = {"plugged": "HandleLidSwitchExternalPower", "battery": "HandleLidSwitch"}
SCREEN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,40}$")
ENTERPRISE = "802.1X"
SCREENS_HEADER = ("-- Written by Bombadil's settings card, and written again whole each time a screen size is picked there:\n"
                  "-- edits by hand are not kept. Your own lines belong in ~/.config/hypr/hyprland.lua, which wins over it.\n")
SIGN_IN = "This network signs in with a name and a password: use the Wi-Fi settings."
NO_PASSWORD_KEY = {"OWE", "OWE-TM"}     # encrypted with no password: nothing to ask the person for


class Refused(Exception):
    """A change that cannot be made, with the sentence that says why."""


def _run(argv: list[str], timeout: float = 3.0, input: str | None = None):
    """One program's answer, or None when it is not there or does not answer in time."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout, check=False,
                              env={**os.environ, "LC_ALL": "C"}, input=input,
                              **({} if input is not None else {"stdin": subprocess.DEVNULL}))
    except (OSError, subprocess.TimeoutExpired):
        return None


def _fields(line: str) -> list[str]:
    """One line of `nmcli -t`: fields separated by ':', a ':' or a backslash inside one escaped."""
    out, cur, i = [], [], 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur.append(line[i + 1])
            i += 1
        elif c == ":":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return out


def _ssid_ok(ssid: str) -> bool:
    return bool(ssid) and len(ssid.encode()) <= 32 and not any(c in ssid for c in "\0\r\n")


def _passwd_value(secret: str) -> str:
    """`secret` as a value in nmcli's passwd-file, which drops the blanks at its ends and reads backslash escapes."""
    return "".join("\\\\" if c == "\\" else f"\\{ord(c):03o}" if c in " \t\v\f" else c for c in secret)


class Controls:
    """Read and set. `runner` is how programs are run (tests give a stand-in)."""

    def __init__(self, runner=_run, which=shutil.which):
        self._run = runner
        self._which = which

    # -- reading -------------------------------------------------------------------------------------------------------

    def read(self, section: str = "quick", scan: bool = False) -> dict:
        """What the card's `section` shows. Keys it does not name are left out, so the card keeps what it has."""
        if section == "wifi":
            return {"wifi": self.wifi(networks=True, scan=scan), "section": section}
        if section == "sound":
            return {"volume": self.volume(), "mic": self.volume(SOURCE), **self.devices(), "section": section}
        if section == "display":
            return {"brightness": self.brightness(), "screens": self.screens(), "section": section}
        if section == "power":
            return {"battery": self.battery(), "profile": self.profile(), "lid": self.lid(), "idle": self.idle(),
                    "section": section}
        return {"wifi": self.wifi(), "bluetooth": self.bluetooth(), "volume": self.volume(),
                "brightness": self.brightness(), "battery": self.battery(), "profile": self.profile(),
                "updates": self.updates(), "section": "quick"}

    def after(self, key: str, section: str = "quick") -> dict:
        """What a change to `key` moved: only that is read again, so a slider costs one program a step."""
        if key in ("volume", "mute"):
            return {"volume": self.volume()}
        if key in ("mic-volume", "mic-mute"):
            return {"mic": self.volume(SOURCE)}
        if key in ("output", "input"):
            return {"volume": self.volume(), "mic": self.volume(SOURCE), **self.devices()}
        if key == "brightness":
            return {"brightness": self.brightness()}
        if key in ("wifi", "connect", "disconnect", "forget"):
            return {"wifi": self.wifi(networks=section == "wifi")}
        if key == "bluetooth":
            return {"bluetooth": self.bluetooth()}
        if key == "power-mode":
            return {"profile": self.profile()}
        if key.startswith("lid-"):
            return {"lid": self.lid()}
        if key == "idle-sleep":
            return {"idle": self.idle()}
        if key == "scale":
            return {"screens": self.screens()}
        return {}

    def volume(self, what: str = SINK) -> dict:
        r = self._run(["wpctl", "get-volume", what]) if self._which("wpctl") else None
        m = re.search(r"Volume:\s*([\d.]+)", r.stdout if r is not None and r.returncode == 0 else "")
        if not m:
            return {"available": False, "why": "No sound output found." if what == SINK else "No microphone found."}
        return {"available": True, "value": round(float(m.group(1)) * 100), "muted": "[MUTED]" in r.stdout}

    def devices(self) -> dict:
        """The speakers and microphones, and which of each is used."""
        out = {"sinks": [], "sources": []}
        r = self._run(["pw-dump"], 4.0) if self._which("pw-dump") else None
        try:
            dump = json.loads(r.stdout) if r is not None and r.returncode == 0 else []
        except ValueError:
            dump = []
        if not isinstance(dump, list):
            return out
        nodes, default = [], {}
        for o in dump:
            if not isinstance(o, dict):
                continue
            kind, info = str(o.get("type", "")), o.get("info") or {}
            if kind.endswith("Interface:Node"):
                nodes.append((o.get("id"), info.get("props") or {}))
            elif kind.endswith("Interface:Metadata"):
                for m in o.get("metadata") or []:
                    if m.get("key") in ("default.audio.sink", "default.audio.source"):
                        v = m.get("value")
                        default[m["key"]] = v.get("name") if isinstance(v, dict) else str(v or "")
        for wanted, key, default_key in (("Audio/Sink", "sinks", "default.audio.sink"),
                                         ("Audio/Source", "sources", "default.audio.source")):
            for node_id, props in nodes:
                if props.get("media.class") != wanted or not isinstance(node_id, int):
                    continue
                name = str(props.get("node.description") or props.get("node.nick") or props.get("node.name") or "Device")
                out[key].append({"id": node_id, "name": name,
                                 "default": props.get("node.name") == default.get(default_key)})
        return out

    def brightness(self) -> dict:
        light = _backlight()
        if light is None:
            return {"available": False, "why": "This screen has no brightness control here."}
        return {"available": True, "value": _brightness_of(*light)}

    def _machine(self) -> hardware.Machine:
        return hardware.Machine()

    def _part(self, key: str) -> tuple[str, str]:
        rows = hardware.probe(names=lambda _ask: {})
        mine = [r.state for r in rows if r.key == key]
        state = next((s for s in (hardware.WORKS, hardware.LIMITED) if s in mine), mine[0] if mine else "")
        return state, hardware.about(rows, key)

    def wifi(self, networks: bool = False, scan: bool = False) -> dict:
        """The radio, what is connected, and with `networks` the ones in the air (`scan` looks afresh)."""
        if not self._which("nmcli"):
            return {"available": False, "why": "Wi-Fi settings need NetworkManager, which is not installed."}
        r = self._run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"], 4.0)
        if r is None or r.returncode != 0:
            return {"available": False, "why": "NetworkManager does not answer."}
        rows = [_fields(line) for line in r.stdout.splitlines() if line.strip()]
        rows = [f for f in rows if len(f) >= 4]
        wired = any(f[1] == "ethernet" and f[2] == "connected" for f in rows)
        mine = next((f for f in rows if f[1] == "wifi"), None)
        if mine is None:
            state, why = self._part("wifi")
            return {"available": False, "wired": wired,
                    "why": why if state and state != hardware.WORKS else "This computer has no Wi-Fi."}
        radio = self._run(["nmcli", "-t", "-f", "WIFI", "radio"])
        on = radio is not None and radio.stdout.strip() == "enabled"
        hard = self._machine().switched_off("wlan") == "hard"
        connected = mine[3] if mine[2] == "connected" else ""
        out = {"available": True, "device": mine[0], "on": on and not hard, "hard": hard, "connected": connected,
               "connecting": mine[2].startswith("connecting"), "wired": wired}
        if networks and out["on"]:
            out["networks"] = self.networks(scan)
        elif networks:
            out["networks"] = []
        return out

    def saved(self) -> list[tuple[str, str]]:
        """The Wi-Fi networks this computer keeps: (name, uuid)."""
        return self._saved() or []

    def _saved(self) -> list[tuple[str, str]] | None:
        """As `saved`, but None when NetworkManager does not say, which is not the same as keeping none."""
        r = self._run(["nmcli", "-t", "-f", "NAME,UUID,TYPE", "connection", "show"], 4.0)
        if r is None or r.returncode != 0:
            return None
        rows = (_fields(line) for line in r.stdout.splitlines())
        return [(f[0], f[1]) for f in rows if len(f) >= 3 and f[2] == "802-11-wireless"]

    def networks(self, scan: bool = False) -> list[dict]:
        """One row for each name in the air, the strongest of it, the one in use first."""
        r = self._run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                       "--rescan", "yes" if scan else "auto"], SCAN_SECONDS)
        if r is None or r.returncode != 0:
            return []
        known = {name for name, _uuid in self.saved()}
        best: dict[str, dict] = {}
        for line in r.stdout.splitlines():
            f = _fields(line)
            if len(f) < 4 or not f[1]:      # (a hidden network has no name: nmtui joins those)
                continue
            security = f[3].strip().strip("-")
            row = {"ssid": f[1], "signal": int(f[2]) if f[2].isdigit() else 0,
                   "secure": bool(set(security.split()) - NO_PASSWORD_KEY),
                   "enterprise": ENTERPRISE in security, "active": f[0].strip() == "*", "known": f[1] in known}
            was = best.get(f[1])
            if was is None or (row["active"], row["signal"]) > (was["active"], was["signal"]):
                best[f[1]] = row
        return sorted(best.values(), key=lambda n: (not n["active"], not n["known"], -n["signal"], n["ssid"].lower()))

    def bluetooth(self) -> dict:
        state, why = self._part("bluetooth")
        if not state:
            return {"available": False, "why": "This computer has no Bluetooth."}
        if not self._which("bluetoothctl"):
            return {"available": False, "why": "Bluetooth settings need BlueZ, which is not installed."}
        hard = self._machine().switched_off("bluetooth") == "hard"
        r = self._run(["bluetoothctl", "show"])
        on = r is not None and re.search(r"^\s*Powered:\s*yes\s*$", r.stdout, re.MULTILINE) is not None
        out = {"available": True, "on": on and not hard, "hard": hard, "connected": []}
        if state not in (hardware.WORKS, hardware.LIMITED) and not on:
            out["why"] = why
        if out["on"]:
            c = self._run(["bluetoothctl", "devices", "Connected"])
            out["connected"] = [m.group(1).strip() for m in
                                re.finditer(r"^Device\s+[0-9A-F:]{17}\s+(.*)$", c.stdout if c else "", re.MULTILINE)]
        return out

    def screens(self) -> list[dict]:
        """The screens Hyprland draws, left to right, with the scales each can be drawn at."""
        r = self._run(["hyprctl", "-j", "monitors", "all"]) if self._which("hyprctl") else None
        try:
            monitors = json.loads(r.stdout) if r is not None and r.returncode == 0 else []
        except ValueError:
            monitors = []
        out = []
        for m in sorted((m for m in monitors if isinstance(m, dict)), key=lambda m: (m.get("x", 0), m.get("y", 0))):
            name, width, height = str(m.get("name", "")), m.get("width"), m.get("height")
            if not name or not width or not height or name.startswith(("HEADLESS", "FALLBACK")):
                continue
            scale = round(float(m.get("scale") or 1), 3)
            title = ("Built-in screen" if name.startswith(("eDP", "LVDS", "DSI"))
                     else str(m.get("model") or m.get("description") or "External screen").strip())
            offered = self.scales(width, height, scale)
            out.append({"name": name, "title": title, "mode": f"{width} × {height}",
                        "hz": round(float(m.get("refreshRate") or 0)),
                        "scale": next((s for s in offered if abs(s - scale) < 0.01), scale),
                        "off": bool(m.get("disabled")), "scales": offered})
        return out

    @staticmethod
    def scales(width: int, height: int, now: float = 1.0) -> list[float]:
        """The scales that give a whole number of pixels to draw at, and never fewer lines than a small screen has."""
        def whole(v: float) -> bool:
            return abs(v - round(v)) < 1e-6
        offered = [s for s in SCALES if whole(width / s) and whole(height / s) and (s == 1 or height / s >= LEAST_LINES)]
        if not any(abs(now - s) < 0.01 for s in offered):
            offered.append(now)
        return sorted(offered)

    def battery(self) -> dict:
        bats = _batteries()
        if not bats:
            return {"present": False, "plugged": True, "text": "No battery: this computer runs on mains power."}
        percent = awake.battery_left()
        status = _read(bats[0] / "status").lower()
        if len(bats) > 1:
            busy = [s for b in bats if (s := _read(b / "status").lower()) in ("charging", "discharging")]
            status = busy[0] if busy else status
        plugged = awake.external_power()
        words = {"charging": "Charging", "full": "Full", "not charging": "Plugged in", "discharging": "On battery"}
        said = words.get(status, "Plugged in" if plugged else "On battery")
        left = _time_left(bats, status)
        text = f"{said}{f', {left}' if left else ''}"
        return {"present": True, "percent": percent, "plugged": plugged, "text": text}

    def profile(self) -> dict:
        if not self._which("powerprofilesctl"):
            return {"available": False, "why": "Power modes need power-profiles-daemon, which is not installed."}
        now = self._run(["powerprofilesctl", "get"])
        listed = self._run(["powerprofilesctl", "list"])
        if now is None or now.returncode != 0:
            return {"available": False, "why": "power-profiles-daemon does not answer."}
        found = re.findall(r"^\s*\*?\s*(power-saver|balanced|performance):\s*$",
                           listed.stdout if listed else "", re.MULTILINE)
        choices = [p for p in ("power-saver", "balanced", "performance") if p in found] or ["power-saver", "balanced"]
        return {"available": True, "value": now.stdout.strip(), "choices": choices}

    def _logind(self, name: str) -> str:
        r = self._run(["busctl", "get-property", "org.freedesktop.login1", "/org/freedesktop/login1",
                       "org.freedesktop.login1.Manager", name])
        m = re.match(r'^s "([a-z-]*)"', r.stdout if r is not None and r.returncode == 0 else "")
        return m.group(1) if m else ""

    def lid(self) -> dict:
        """What a closed lid does, plugged in and on battery: "awake", "sleep", or "other" (a file of the person's)."""
        out = {"available": bool(_batteries())}
        for where, key in LID_KEYS.items():
            value = self._logind(key)
            if not value and where == "plugged":
                value = self._logind("HandleLidSwitch")
            out[where] = "awake" if value in LID_AWAKE else "sleep" if value in LID_SLEEP else "other" if value else ""
        return out

    def idle(self) -> dict:
        return {"minutes": idle_minutes(), "choices": list(IDLE_CHOICES)}

    def updates(self) -> str:
        """The quiet row about what is waiting, from the last look (updates.json); "" when nothing waits."""
        return update_card.summary(updates.read_waiting())

    # -- setting -------------------------------------------------------------------------------------------------------

    def set(self, key: str, value, screen: str = "") -> tuple[bool, str]:
        """One change. (True, "") when it is made, else (False, why)."""
        try:
            handler = {"volume": self._set_volume, "mute": self._set_mute, "mic-volume": self._set_mic_volume,
                       "mic-mute": self._set_mic_mute, "output": self._set_device, "input": self._set_device,
                       "brightness": self._set_brightness, "wifi": self._set_wifi, "bluetooth": self._set_bluetooth,
                       "power-mode": self._set_profile, "lid-plugged": self._set_lid, "lid-battery": self._set_lid,
                       "idle-sleep": self._set_idle, "scale": self._set_scale}.get(key)
            if handler is None:
                raise Refused("There is no setting by that name.")
            if key == "scale":
                handler(screen, value)
            elif key in ("output", "input"):
                handler(key, value)
            elif key.startswith("lid-"):
                handler(key.removeprefix("lid-"), value)
            else:
                handler(value)
        except Refused as why:
            return False, str(why)
        return True, ""

    @staticmethod
    def _percent(value) -> int:
        try:
            number = float(str(value).rstrip("%"))
        except (TypeError, ValueError):
            raise Refused("That is not a number from 0 to 100.") from None
        if not math.isfinite(number) or not 0 <= number <= 100:
            raise Refused("That is not a number from 0 to 100.")
        return round(number)

    @staticmethod
    def _switch(value) -> bool:
        said = str(value).strip().lower()
        if said in ("true", "on", "1", "yes"):
            return True
        if said in ("false", "off", "0", "no"):
            return False
        raise Refused("That is on or off.")

    def _do(self, argv: list[str], failed: str, timeout: float = 5.0, input: str | None = None):
        r = self._run(argv, timeout, input)
        if r is None or r.returncode != 0:
            raise Refused(failed)
        return r

    def _level(self, what: str, value, missing: str) -> None:
        percent = self._percent(value)
        self._do(["wpctl", "set-volume", "-l", "1.0", what, f"{percent}%"], missing)
        if percent and what == SINK:     # louder means: I want to hear it (as the key does)
            self._run(["wpctl", "set-mute", what, "0"], 3.0)

    def _set_volume(self, value) -> None:
        self._level(SINK, value, "No sound output found.")

    def _set_mic_volume(self, value) -> None:
        self._level(SOURCE, value, "No microphone found.")

    def _set_mute(self, value) -> None:
        self._do(["wpctl", "set-mute", SINK, "1" if self._switch(value) else "0"], "No sound output found.")

    def _set_mic_mute(self, value) -> None:
        self._do(["wpctl", "set-mute", SOURCE, "1" if self._switch(value) else "0"], "No microphone found.")

    def _set_device(self, which: str, value) -> None:
        listed = self.devices()["sinks" if which == "output" else "sources"]
        try:
            node = int(value)
        except (TypeError, ValueError):
            raise Refused("That device is not there.") from None
        if node not in [d["id"] for d in listed]:
            raise Refused("That device is not there any more.")
        self._do(["wpctl", "set-default", str(node)], "The sound did not move.")

    def _set_brightness(self, value) -> None:
        percent = max(1, self._percent(value))
        light = _backlight()
        if light is None:
            raise Refused("This screen has no brightness control here.")
        folder, most = light
        self._undim()
        # The measure the keys and the card show: even steps to the eye (the fourth root of the light), from the darkest
        # a key goes to. The value that reads back as `percent` is computed, so the slider stays where it was put.
        def seen(raw: int) -> int:
            return math.ceil(1000 * (raw / most) ** 0.25 - 1e-9)
        floor = _darkest(most)
        dark = seen(floor)
        want = dark + math.ceil(percent * (1000 - dark) / 100)
        raw = min(most, max(floor, math.ceil(most * (want / 1000) ** 4 - 1e-6)))
        self._do(["brightnessctl", "-q", "-c", "backlight", "-d", folder.name, "set", str(raw)],
                 "The brightness did not change.")

    def _undim(self) -> None:
        """A screen dimmed because nobody was there gets its own light back first, as the keys do."""
        run = os.environ.get("XDG_RUNTIME_DIR")
        screen = Path(__file__).resolve().parents[2] / "share" / "lock" / "screen"
        if run and (Path(run) / "bombadil" / "dimmed").exists() and screen.exists():
            self._run(["bash", str(screen), "undim"], 5.0)

    def _set_wifi(self, value) -> None:
        on = self._switch(value)
        if on:
            blocked = self._machine().switched_off("wlan")
            if blocked == "hard":
                raise Refused("A key or a switch on the computer keeps the Wi-Fi off.")
            if blocked == "soft":
                self._run(["rfkill", "unblock", "wlan"], 3.0)
        self._do(["nmcli", "radio", "wifi", "on" if on else "off"], "The Wi-Fi did not change.")

    def connect(self, ssid: str, password: str | None = None) -> tuple[bool, str, bool]:
        """Join `ssid`: (made it, why not, whether a password would help). The password goes to nmcli on its input.
        A join that fails never deletes a network kept here: a new password is handed to the profile it has, and only
        a new WEP key replaces the profile, once the new one is up."""
        ssid = str(ssid or "")
        if not _ssid_ok(ssid):
            return False, "That is not a network's name.", False
        if password is not None and (len(password) < 8 or len(password) > 64 or any(c in password for c in "\0\r\n")):
            return False, "A Wi-Fi password has 8 to 63 characters.", True
        saved = self._saved()
        if saved is None:      # (not knowing what is kept, a failed join could not be cleared away safely)
            return False, "NetworkManager does not answer.", False
        mine = [uuid for name, uuid in saved if name == ssid]
        if mine:
            return self._join_kept(ssid, mine[0], password, [name for name, _ in saved])
        wait = ["nmcli", "-w", str(NMCLI_WAIT)]
        budget = NMCLI_WAIT + 10
        if password is None:
            network = next((n for n in self.networks() if n["ssid"] == ssid), None)
            if network is not None and network["enterprise"]:
                return False, SIGN_IN, False
            if network is not None and network["secure"]:
                return False, "This network needs its password.", True
            r = self._run([*wait, "device", "wifi", "connect", ssid], budget)
        else:
            r = self._run([*wait, "--ask", "device", "wifi", "connect", ssid], budget, password + "\n")
        if r is not None and r.returncode == 0:
            return True, "", False
        # nmcli keeps a network it could not join, with the password that did not work: that would be taken for good.
        # (There was none of this name before, so what is there now is what this join made.)
        for name, uuid in self.saved():
            if name == ssid:
                self._run(["nmcli", "connection", "delete", "uuid", uuid], 10.0)
        return False, *self._why_not(ssid, r, password)

    def _join_kept(self, ssid: str, uuid: str, password: str | None, names: list[str]) -> tuple[bool, str, bool]:
        """Bring up a network kept here, giving its profile `password` if NetworkManager asks for one. `names` are those
        of all the kept networks."""
        up = ["connection", "up", "uuid", uuid]
        if password is None:
            r = self._run(["nmcli", "-w", str(NMCLI_WAIT), *up], NMCLI_WAIT + 10)
            if r is not None and r.returncode == 0:
                return True, "", False
        kind = self._key_mgmt(uuid)
        if kind.startswith("wpa-eap") or kind == "ieee8021x":
            return False, SIGN_IN, False
        wep = kind == "none"
        if password is not None:
            if wep:
                return self._join_anew(ssid, uuid, password, names)
            r = self._run(["nmcli", "-w", str(PASSWORD_WAIT), *up, "passwd-file", "/dev/stdin"], PASSWORD_WAIT + 10,
                          f"802-11-wireless-security.psk:{_passwd_value(password)}\n")
            if r is not None and r.returncode == 0:
                return True, "", False
        why, need = self._why_not(ssid, r, password)
        # nmcli gives the same password each time it is asked, so a wrong one may only show as the wait running out. A
        # wrong WEP key that is kept shows no other way either, and it has to be asked for to be typed anew.
        if not need and (password is not None or wep) and self._key_may_be_wrong(r, wep):
            return False, f"Could not connect to {ssid}: check the password and try again.", True
        return False, why, need

    def _join_anew(self, ssid: str, uuid: str, password: str, names: list[str]) -> tuple[bool, str, bool]:
        """A new key for a kept WEP network. NetworkManager does not ask for a WEP key it has stored once it has worked,
        so one handed to the profile would not be read. The network is joined afresh under a name of its own, and the
        old profile goes only when the new one is up."""
        name = f"{ssid} (new key)"
        while name in names:
            name += " +"
        r = self._run(["nmcli", "-w", str(NMCLI_WAIT), "--ask", "device", "wifi", "connect", ssid, "name", name],
                      NMCLI_WAIT + 10, password + "\n")
        made = [u for n, u in self.saved() if n == name]
        if r is not None and r.returncode == 0:
            if made:
                self._run(["nmcli", "connection", "delete", "uuid", uuid], 10.0)
                self._run(["nmcli", "connection", "modify", "uuid", made[0], "connection.id", ssid], 10.0)
            return True, "", False
        for u in made:
            self._run(["nmcli", "connection", "delete", "uuid", u], 10.0)
        why, need = self._why_not(ssid, r, password)
        if not need and self._key_may_be_wrong(r, True):
            return False, f"Could not connect to {ssid}: check the password and try again.", True
        return False, why, need

    @staticmethod
    def _key_may_be_wrong(r, wep: bool) -> bool:
        """A failed join that does not say why, as a wrong key does not: the wait ran out, or with WEP, where any key is
        let in, no address came."""
        return r is None or r.returncode == NMCLI_TIMED_OUT or (wep and "IP configuration" in (r.stderr or ""))

    def _key_mgmt(self, uuid: str) -> str:
        """How the kept network `uuid` is locked, in NetworkManager's word: "none" is WEP, "" is not known or open."""
        r = self._run(["nmcli", "-g", "802-11-wireless-security.key-mgmt", "connection", "show", "uuid", uuid], 4.0)
        return r.stdout.strip() if r is not None and r.returncode == 0 else ""

    @staticmethod
    def _why_not(ssid: str, r, password: str | None) -> tuple[str, bool]:
        said = (r.stderr if r is not None else "") or ""
        # With a wrong password NetworkManager asks a second time. `nmcli --ask` then finds its input at an end and
        # leaves with nothing on its error output: what shows it is the question, twice, on its output.
        again = password is not None and r is not None and (r.stdout or "").count(ASKED) >= 2
        if again or re.search(r"secrets were required|no secrets|802-11-wireless-security|password", said, re.IGNORECASE):
            return ("That password did not work." if password is not None else
                    f"{ssid} needs its password.", True)
        if re.search(r"no network with ssid|not found", said, re.IGNORECASE):
            return f"{ssid} is not in range any more.", False
        return f"Could not connect to {ssid}.", False

    def disconnect(self) -> tuple[bool, str]:
        now = self.wifi()
        if not now.get("connected"):
            return False, "Wi-Fi is not connected."
        r = self._run(["nmcli", "device", "disconnect", now["device"]], 15.0)
        return (True, "") if r is not None and r.returncode == 0 else (False, "The Wi-Fi did not disconnect.")

    def forget(self, ssid: str) -> tuple[bool, str]:
        mine = [uuid for name, uuid in self.saved() if name == ssid]
        if not mine:
            return False, "That network is not kept here."
        for uuid in mine:
            r = self._run(["nmcli", "connection", "delete", "uuid", uuid], 10.0)
            if r is None or r.returncode != 0:
                return False, "That network could not be forgotten."
        return True, ""

    def _set_bluetooth(self, value) -> None:
        on = self._switch(value)
        if on:
            if self._machine().switched_off("bluetooth") == "hard":
                raise Refused("A key or a switch on the computer keeps the Bluetooth off.")
            self._run(["rfkill", "unblock", "bluetooth"], 3.0)
        r = self._run(["bluetoothctl", "power", "on" if on else "off"], 5.0)
        if on and (r is None or r.returncode != 0):
            # (BlueZ takes a moment to find an adapter that was just unblocked)
            r = self._run(["bluetoothctl", "power", "on"], 8.0)
        if r is None or r.returncode != 0:
            raise Refused("The Bluetooth did not change: its service may not be running.")

    def _set_profile(self, value) -> None:
        if value not in POWER_TITLES:
            raise Refused("There is no such power mode.")
        self._do(["powerprofilesctl", "set", value], f"This computer has no {POWER_TITLES[value]} setting.")

    def _set_lid(self, where: str, value) -> None:
        """Write the one side that was chosen into the card's own logind file, and keep what that file has of the other.
        A side the person did not choose here is never written, and a choice is written even when it is Bombadil's own,
        so that it wins over an earlier file."""
        if value not in ("awake", "sleep"):
            raise Refused("A closed lid sleeps or stays awake.")
        needs = "Changing what the lid does needs your password: see /etc/systemd/logind.conf.d."
        keys = self._lid_kept(needs)
        keys[LID_KEYS[where]] = "ignore" if value == "awake" else "suspend"
        lines = ["# Written by Bombadil's settings card, with what was chosen there.",
                 "# It wins over /usr/lib/systemd/logind.conf.d/50-bombadil.conf.",
                 "[Login]", *(f"{k}={v}" for k, v in keys.items())]
        self._do(["sudo", "-n", "mkdir", "-p", str(Path(LID_FILE).parent)], "Changing the lid needs your password.")
        self._do(["sudo", "-n", "tee", LID_FILE], needs, input="\n".join(lines) + "\n")
        self._do(["sudo", "-n", "systemctl", "reload", "systemd-logind"], "logind did not take the new setting.", 15.0)
        said = self.lid()[where]
        if said and said != value:
            raise Refused("Another file in /etc/systemd/logind.conf.d says otherwise.")

    def _lid_kept(self, needs: str) -> dict[str, str]:
        """The keys the card's logind file has, each with its value as written."""
        try:
            text = Path(LID_FILE).read_text(errors="replace")
        except FileNotFoundError:
            return {}
        except OSError:     # (written under a umask that lets only root read it)
            text = self._do(["sudo", "-n", "cat", LID_FILE], needs).stdout
        return dict(m.groups() for m in re.finditer(r"^[ \t]*(\w+)[ \t]*=[ \t]*(.*?)[ \t]*$", text, re.MULTILINE))

    def _set_idle(self, value) -> None:
        said = str(value).strip().lower()
        try:
            minutes = 0 if said == "never" else int(said)
        except ValueError:
            raise Refused("That is a number of minutes, or never.") from None
        if minutes not in IDLE_CHOICES:
            raise Refused("It sleeps after 10, 20 or 60 minutes, or never.")
        _write(idle_file(), f"# How long nobody is there before an unused laptop on battery sleeps, in minutes (0 never).\n"
                            f"sleep_after_minutes={minutes}\n")
        r = self._run(["systemctl", "--user", "try-restart", "bombadil-idle.service"], 10.0)
        if r is None or r.returncode != 0:
            raise Refused("It is kept, and counts from the next sign-in.")

    def _set_scale(self, screen: str, value) -> None:
        if not SCREEN_NAME.match(screen or ""):
            raise Refused("There is no such screen.")
        try:
            scale = round(float(value), 3)
        except (TypeError, ValueError):
            raise Refused("That is not a scale.") from None
        mine = next((s for s in self.screens() if s["name"] == screen), None)
        if mine is None:
            raise Refused("There is no such screen.")
        if not any(abs(scale - s) < 0.01 for s in mine["scales"]):
            raise Refused("This screen cannot be drawn at that scale.")
        # Only the scale: Hyprland keeps the rest of the rule the screen has, so its mode and place stay.
        self._do(["hyprctl", "-r", "eval", f'hl.monitor({{ output = "{screen}", scale = {scale:g} }})'],
                 "The screen did not change.")
        chosen = screen_scales()
        chosen[screen] = scale
        _write(screens_file(), SCREENS_HEADER +
               "return {\n" + "".join(f'  ["{n}"] = {s:g},\n' for n, s in sorted(chosen.items())
                                      if SCREEN_NAME.match(n)) + "}\n")


def idle_file() -> Path:
    return paths.config_dir() / "idle.conf"


def screens_file() -> Path:
    return paths.config_dir() / "screens.lua"


def idle_minutes() -> int:
    """As bombadil-idle reads it: the last line that says so, else the default."""
    found = re.findall(r"^sleep_after_minutes=(\d{1,4})$", _read_text(idle_file()), re.MULTILINE)
    return int(found[-1]) if found else IDLE_DEFAULT


def screen_scales() -> dict[str, float]:
    return {m.group(1): float(m.group(2))
            for m in re.finditer(r'^\s*\["([A-Za-z0-9_.-]+)"\]\s*=\s*([\d.]+),?\s*$', _read_text(screens_file()), re.MULTILINE)}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def _write(path: Path, text: str) -> None:
    """Whole or not at all: a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)
