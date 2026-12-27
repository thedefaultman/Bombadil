"""The laptop's own keys, the lid and the screens: bombadil-key (packaging/bombadil/root/usr/bin/bombadil-key) run for
real against made-up wpctl, brightnessctl, hyprctl and the rest, and Bombadil's part of the Hyprland config
(share/hypr/bombadil.lua) run in a real Lua against a made-up `hl`. What the bar draws is tests/test_level_qml.py."""

import fcntl
import re
import shutil
import stat
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KEY = ROOT / "packaging" / "bombadil" / "root" / "usr" / "bin" / "bombadil-key"
LUA = ROOT / "share" / "hypr" / "bombadil.lua"
BAR = "ipc -p /usr/share/bombadil/shell/shell.qml call -- level show"

# Every program the script runs, in one: it notes what it was asked in $FAKE/log and does about what the real one does.
FAKE = r"""#!/bin/bash
name=${0##*/}
echo "$name $*" >>"$FAKE/log"
[[ -e $FAKE/fail-$name ]] && exit "$(<"$FAKE/fail-$name")"
case $name in
    wpctl)
        # One file per device: "45 false".
        for a in "$@"; do [[ $a == @* ]] && at=$FAKE/$a; done
        [[ -e $at ]] || exit 1
        [[ $1 == get-volume && -e $FAKE/mum ]] && exit 1
        # (whole or not at all: another run reads it any time)
        keep() { echo "$v $m" >"$at.$$" && mv "$at.$$" "$at"; }
        read -r v m <"$at"
        [[ -e $FAKE/slow ]] && sleep "$(<"$FAKE/slow")"
        case $1 in
            get-volume)
                printf 'Volume: %d.%02d' $((v / 100)) $((v % 100))
                [[ $m == true ]] && printf ' [MUTED]'
                echo ;;
            set-volume)
                [[ $* == *5%+* ]] && v=$((v + 5))
                [[ $* == *5%-* ]] && v=$((v > 5 ? v - 5 : 0))
                [[ $* == *"-l 1 "* ]] && ((v > 100)) && v=100
                keep ;;
            set-mute)
                case ${*: -1} in
                    toggle) [[ $m == true ]] && m=false || m=true ;;
                    0) m=false ;;
                esac
                keep ;;
        esac ;;
    brightnessctl)
        # As version 0.5.1 counts: a step of the fourth root, never under -n.
        for ((i = 1; i <= $#; i++)); do
            case ${!i} in
                -d) i=$((i + 1)); dev=$BOMBADIL_SYS/class/backlight/${!i} ;;
                --device=*) dev=$BOMBADIL_SYS/class/backlight/${!i#*=} ;;
                -n*) low=${!i#-n} ;;
                5%+) by=5 ;;
                5%-) by=-5 ;;
                [0-9]*) echo "${!i}" >"$dev/brightness"; exit ;;
            esac
        done
        awk -v c="$(<"$dev/brightness")" -v m="$(<"$dev/max_brightness")" -v by="$by" -v low="$low" 'BEGIN {
            p = (c / m) ^ 0.25 * 100 + by; if (p < 0) p = 0
            n = int((p / 100) ^ 4 * m + 0.5); if (n == c) n += by > 0 ? 1 : -1
            if (n < low) n = low; if (n > m) n = m; print n }' >"$FAKE/new" && cat "$FAKE/new" >"$dev/brightness" ;;
    quickshell)
        # The real one (0.3.2) takes a bare "show" for its own `ipc show` and refuses the rest.
        [[ " $* " == *" show "* && " $* " != *" -- "* ]] && exit 109
        mkdir "$FAKE/talking" 2>/dev/null || echo overlap >>"$FAKE/overlap"
        [[ -e $FAKE/hang ]] && exec sleep 30
        sleep "$([[ -e $FAKE/slow ]] && cat "$FAKE/slow" || echo 0)"
        [[ -e $FAKE/slow-bar ]] && sleep "$(<"$FAKE/slow-bar")"
        echo "${*: -3}" >>"$FAKE/shown"
        rmdir "$FAKE/talking" 2>/dev/null ;;
    hyprctl)
        [[ $1 == reload && -e $FAKE/monitors-after-reload ]] && mv "$FAKE/monitors-after-reload" "$FAKE/monitors"
        [[ $1 == monitors && -e $FAKE/monitors ]] && cat "$FAKE/monitors" ;;
    busctl)
        [[ $* == "get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed" ]] \
            && [[ -e $FAKE/lid ]] && echo "b $(<"$FAKE/lid")" || exit 1 ;;
    grim) echo "picture ${*: -1}" >"${*: -1}" ;;
    wl-copy) cat >"$FAKE/clipboard" ;;
    xdg-user-dir) [[ -e $FAKE/pictures ]] && cat "$FAKE/pictures" || echo "$HOME" ;;
esac
exit 0
"""
PROGRAMS = ("wpctl", "brightnessctl", "quickshell", "hyprctl", "grim", "wl-copy", "xdg-user-dir", "playerctl",
            "bombadil-lock", "busctl")


def monitor(name, focused=False, disabled=False):
    """A screen as `hyprctl monitors all` prints it (Hyprland 0.57.2, src/ipc/s1/Commands.cpp)."""
    return (f"Monitor {name} (ID 0):\n\t1920x1200@60.00200 at 0x0\n\tdescription: Somebody Else (ID 7) focused: yes\n"
            f"\tmake: X\n\tscale: 1.5\n\ttransform: 0\n\tfocused: {'yes' if focused else 'no'}\n\tdpmsStatus: 1\n"
            f"\tdisabled: {'true' if disabled else 'false'}\n\tmirrorOf: none\n\n")


class Laptop:
    def __init__(self, tmp_path):
        self.at = tmp_path / "fake"
        self.sys = tmp_path / "sys"
        self.home = tmp_path / "home"
        self.run_dir = tmp_path / "run"
        bin_ = tmp_path / "bin"
        for d in (self.at, self.sys, self.home, self.run_dir, bin_):
            d.mkdir()
        self.bin = bin_
        for name in PROGRAMS:
            (bin_ / name).write_text(FAKE)
            (bin_ / name).chmod(0o755)
        self.sound(40)
        self.env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.run_dir),
                    "FAKE": str(self.at), "BOMBADIL_SYS": str(self.sys), "TZ": "UTC", "BOMBADIL_SHARE": str(ROOT)}

    def sound(self, volume, muted=False, device="SINK"):
        (self.at / f"@DEFAULT_AUDIO_{device}@").write_text(f"{volume} {str(muted).lower()}\n")

    def heard(self, device="SINK"):
        volume, muted = (self.at / f"@DEFAULT_AUDIO_{device}@").read_text().split()
        return int(volume), muted == "true"

    def light(self, name, now, most, type_="raw", enabled=None):
        dev = self.sys / "class" / "backlight" / name
        dev.mkdir(parents=True)
        (dev / "brightness").write_text(f"{now}\n")
        (dev / "max_brightness").write_text(f"{most}\n")
        (dev / "type").write_text(f"{type_}\n")
        if enabled is not None:
            (dev / "device").mkdir()
            (dev / "device" / "enabled").write_text(f"{enabled}\n")
        return dev

    def fail(self, name, code=1):
        (self.at / f"fail-{name}").write_text(str(code))

    def start(self, *args):
        return subprocess.Popen([str(KEY), *args], env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)

    def press(self, *args, rc=0):
        p = self.start(*args)
        out, err = p.communicate(timeout=30)
        assert (p.returncode, out) == (rc, ""), err
        assert rc == 2 or err == "", err
        return p

    @property
    def log(self):
        path = self.at / "log"
        return path.read_text().splitlines() if path.exists() else []

    @property
    def shown(self):
        path = self.at / "shown"
        return path.read_text().splitlines() if path.exists() else []


@pytest.fixture
def laptop(tmp_path):
    return Laptop(tmp_path)


# -- the sound --

def test_louder_is_five_more_and_the_bar_shows_where_it_is_now(laptop):
    laptop.press("volume-up")
    assert laptop.heard() == (45, False) and laptop.shown == ["volume 45 false"]
    assert f"quickshell {BAR} volume 45 false" in laptop.log
    # The change is made before anything is shown.
    assert laptop.log.index("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+") < laptop.log.index(
        f"quickshell {BAR} volume 45 false")


def test_the_volume_never_goes_above_a_hundred(laptop):
    laptop.sound(98)
    laptop.press("volume-up")
    laptop.press("volume-up")
    assert laptop.heard() == (100, False) and laptop.shown[-1] == "volume 100 false"
    laptop.sound(150)                                  # (somebody else's setting: the key brings it back in)
    laptop.press("volume-up")
    assert laptop.heard()[0] == 100


def test_louder_turns_the_sound_on_again_and_quieter_does_not(laptop):
    laptop.sound(40, muted=True)
    laptop.press("volume-down")
    assert laptop.heard() == (35, True) and laptop.shown[-1] == "volume 35 true"
    laptop.press("volume-up")
    assert laptop.heard() == (40, False) and laptop.shown[-1] == "volume 40 false"


def test_mute_and_the_microphone_turn_their_own_thing_off_and_on(laptop):
    laptop.sound(70, device="SOURCE")
    laptop.press("mute")
    assert laptop.heard() == (40, True) and laptop.heard("SOURCE") == (70, False)
    laptop.press("mic-mute")
    assert laptop.heard("SOURCE") == (70, True)
    laptop.press("mic-mute")
    laptop.press("mute")
    assert laptop.shown == ["volume 40 true", "mic 70 true", "mic 70 false", "volume 40 false"]


@pytest.mark.parametrize("action, device, says", [("volume-up", "SINK", "no-sound"), ("volume-down", "SINK", "no-sound"),
                                                  ("mute", "SINK", "no-sound"), ("mic-mute", "SOURCE", "no-mic")])
def test_a_machine_with_nothing_to_hear_or_speak_with_says_so(laptop, action, device, says):
    (laptop.at / f"@DEFAULT_AUDIO_{device}@").unlink(missing_ok=True)
    laptop.press(action, rc=1)
    assert laptop.shown == [f"{says} 0 false"]


def test_a_level_that_cannot_be_read_is_not_shown_as_nothing(laptop):
    (laptop.at / "mum").touch()
    laptop.press("volume-down")
    assert laptop.heard() == (35, False) and laptop.shown == []         # not "Volume 0%"


# -- a bar that is not there, and a key that is held --

def test_the_key_works_with_the_bar_down(laptop):
    laptop.fail("quickshell", 255)
    laptop.press("volume-up")
    assert laptop.heard() == (45, False)
    (laptop.bin / "quickshell").unlink()
    laptop.press("volume-up")
    assert laptop.heard() == (50, False)


def test_a_bar_that_hangs_costs_a_second_once_and_no_key_after_it_waits(laptop):
    (laptop.at / "hang").touch()
    first = laptop.start("volume-up")
    deadline = time.monotonic() + 10
    while not any(line.startswith("quickshell") for line in laptop.log):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    start = time.monotonic()
    laptop.press("volume-up")
    assert laptop.heard() == (50, False) and time.monotonic() - start < 0.9     # it does not queue up behind the first
    first.communicate(timeout=10)
    assert first.returncode == 0


def test_a_bar_on_a_slow_machine_still_gets_the_level(laptop):
    (laptop.at / "slow-bar").write_text("1.5")      # (starting quickshell to say it takes that long where all is emulated)
    laptop.press("volume-up")
    assert laptop.shown == ["volume 45 false"]


def test_a_held_key_makes_one_line_of_levels_that_ends_where_the_sound_is(laptop):
    """Forty presses at once, on a slow machine: nothing overlaps at the bar, no older level comes after a newer one,
    the last one shown is the truth, and the runs do not pile up."""
    laptop.sound(0)
    (laptop.at / "slow").write_text("0.03")
    start = time.monotonic()
    runs = [laptop.start("volume-up") for _ in range(40)]
    for p in runs:
        _, err = p.communicate(timeout=30)
        assert p.returncode == 0 and err == ""
    took = time.monotonic() - start
    values = [int(line.split()[1]) for line in laptop.shown]
    assert not (laptop.at / "overlap").exists()
    assert values == sorted(values) and values[-1] == laptop.heard()[0] >= 10
    # Forty of them one after another would take 40 * (3 * 0.03 for the sound + 0.03 for the bar), and the machine's own.
    assert took < 4.8, took
    assert sorted(p.name for p in (laptop.run_dir / "bombadil").glob("key-show.*")) == []


def test_a_press_that_would_wait_too_long_is_dropped_and_changes_nothing(laptop):
    run = laptop.run_dir / "bombadil"
    run.mkdir()
    with (run / "key-change.lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        start = time.monotonic()
        laptop.press("volume-up")
        assert time.monotonic() - start < 2 and laptop.heard() == (40, False) and laptop.shown == []
    laptop.press("volume-up")
    assert laptop.heard() == (45, False)


def test_it_works_without_a_place_for_its_locks(laptop):
    del laptop.env["XDG_RUNTIME_DIR"]
    laptop.press("volume-up")
    laptop.env["XDG_RUNTIME_DIR"] = "/proc/nowhere"
    laptop.press("volume-up")
    assert laptop.heard() == (50, False) and laptop.shown == ["volume 45 false", "volume 50 false"]


# -- the screen's light --

def lights(laptop, name):
    return int((laptop.sys / "class/backlight" / name / "brightness").read_text())


@pytest.mark.parametrize("most", [7, 15, 100, 255, 937, 4095, 96000, 400000, 19393939])
def test_the_screen_goes_down_to_a_hundredth_and_never_dark(laptop, most):
    laptop.light("intel_backlight", most, most)
    seen = []
    for _ in range(24):
        laptop.press("brightness-down")
        seen.append(lights(laptop, "intel_backlight"))
    assert seen[-1] == max(1, most // 100) and min(seen) >= 1
    levels = [int(line.split()[1]) for line in laptop.shown]
    assert levels == sorted(levels, reverse=True) and levels[-1] == 1 and all(line.startswith("brightness ")
                                                                              for line in laptop.shown)
    for _ in range(24):
        laptop.press("brightness-up")
    assert lights(laptop, "intel_backlight") == most and laptop.shown[-1] == "brightness 100 false"


def test_only_the_screens_light_is_touched_never_a_keyboards(laptop):
    keys = laptop.sys / "class" / "leds" / "tpacpi::kbd_backlight"
    keys.mkdir(parents=True)
    (keys / "brightness").write_text("1\n")
    (keys / "max_brightness").write_text("2\n")
    laptop.press("brightness-up", rc=1)
    assert laptop.shown == ["no-brightness 0 false"] and not any(x.startswith("brightnessctl") for x in laptop.log)
    laptop.light("amdgpu_bl1", 100, 255)
    laptop.press("brightness-up")
    [asked] = [x for x in laptop.log if x.startswith("brightnessctl")]
    assert asked == "brightnessctl -q -c backlight -d amdgpu_bl1 -e4 -n2 set 5%+"
    assert (keys / "brightness").read_text() == "1\n"


@pytest.mark.parametrize("lights_, taken", [
    ({"acpi_video0": ("firmware", None), "intel_backlight": ("raw", "enabled")}, "acpi_video0"),
    ({"nvidia_0": ("raw", None), "zz_intel": ("raw", "enabled")}, "zz_intel"),
    ({"a_raw": ("raw", "disabled"), "b_platform": ("platform", None), "c_raw": ("raw", "enabled")}, "b_platform"),
])
def test_of_two_lights_it_takes_the_one_the_kernel_says_to(laptop, lights_, taken):
    for name, (type_, enabled) in lights_.items():
        laptop.light(name, 100, 100, type_, enabled)
    laptop.press("brightness-down")
    assert {n for n in lights_ if lights(laptop, n) != 100} == {taken}


def test_a_light_that_cannot_be_set_is_said(laptop):
    laptop.light("intel_backlight", 50, 100)
    laptop.fail("brightnessctl")
    laptop.press("brightness-up", rc=1)
    assert laptop.shown == ["no-brightness 0 false"]


@pytest.mark.parametrize("key, now", [("brightness-up", 2580), ("brightness-down", 1603)])
def test_on_a_screen_that_was_dimmed_a_key_counts_from_the_light_it_had(laptop, key, now):
    """The first key after five minutes: hypridle gives the light back at the same moment, and a step that counted from
    the dim one could come after it and leave the screen dark."""
    laptop.light("intel_backlight", 2048, 4096)
    dimmer = ["bash", str(ROOT / "share" / "lock" / "screen")]
    subprocess.run([*dimmer, "dim"], env=laptop.env, check=True)
    assert lights(laptop, "intel_backlight") == 409
    laptop.press(key)
    assert lights(laptop, "intel_backlight") == now
    subprocess.run([*dimmer, "undim"], env=laptop.env, check=True)     # hypridle's own, late: nothing left to undo
    assert lights(laptop, "intel_backlight") == now


# -- music, pictures, the lock --

@pytest.mark.parametrize("action, asked", [("play", "play-pause"), ("next", "next"), ("previous", "previous")])
def test_the_media_keys_ask_the_player_and_say_when_there_is_none(laptop, action, asked):
    laptop.press(action)
    assert laptop.log == [f"playerctl {asked}"]
    laptop.fail("playerctl")
    laptop.press(action, rc=1)
    assert laptop.shown == ["no-player 0 false"]


def test_a_picture_of_the_screen_the_person_is_on_is_saved_dated_and_copied(laptop):
    (laptop.at / "monitors").write_text(monitor("HDMI-A-1", focused=True) + monitor("eDP-1"))
    before = time.strftime("%Y-%m-%d %H.%M", time.gmtime())
    laptop.press("screenshot")
    laptop.press("screenshot")
    laptop.press("screenshot")
    files = sorted((laptop.home / "Pictures" / "Screenshots").iterdir())
    assert len(files) == 3                               # (three in one second are three files)
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d( \d+)?\.png", f.name) for f in files)
    assert files[0].name[:10] == before[:10]
    assert next(x for x in laptop.log if x.startswith("grim ")).startswith("grim -o HDMI-A-1 ")
    assert "wl-copy --type image/png" in laptop.log
    assert (laptop.at / "clipboard").read_text() in {f.read_text() for f in files}
    assert laptop.shown == ["screenshot 0 false"] * 3


def test_the_pictures_folder_is_the_persons_own(laptop):
    (laptop.at / "pictures").write_text(f"{laptop.home}/Bilder\n")
    laptop.press("screenshot")
    assert len(list((laptop.home / "Bilder" / "Screenshots").glob("*.png"))) == 1 and not (laptop.home / "Pictures").exists()
    # (no xdg-user-dir at all)
    (laptop.bin / "xdg-user-dir").unlink()
    laptop.press("screenshot")
    assert len(list((laptop.home / "Pictures" / "Screenshots").glob("*.png"))) == 1


def test_a_picture_that_fails_leaves_no_empty_file_and_one_that_cannot_be_copied_is_still_saved(laptop):
    laptop.fail("wl-copy")
    laptop.press("screenshot")
    folder = laptop.home / "Pictures" / "Screenshots"
    assert len(list(folder.iterdir())) == 1 and laptop.shown == ["screenshot 0 false"]
    laptop.fail("grim")
    laptop.press("screenshot", rc=1)
    assert len(list(folder.iterdir())) == 1 and laptop.shown[-1] == "no-picture 0 false"


def test_lock_says_nothing_when_it_locks_and_why_when_it_does_not(laptop):
    laptop.press("lock")
    assert laptop.log == ["bombadil-lock "] and laptop.shown == []
    laptop.fail("bombadil-lock", 3)
    laptop.press("lock", rc=1)
    laptop.fail("bombadil-lock", 4)
    laptop.press("lock", rc=1)
    assert laptop.shown == ["no-password 0 false", "no-lock 0 false"]


# -- the lid --

def asked(laptop, *names):
    return [x for x in laptop.log if x.split()[0] in names and not x.startswith("hyprctl monitors")]


def test_a_closed_lid_with_another_screen_turns_the_inner_one_off_and_locks_nothing(laptop):
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True) + monitor("DP-3"))
    laptop.press("lid-close")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ['hyprctl -r eval hl.monitor({ output = "eDP-1", disabled = true })']


@pytest.mark.parametrize("others", ["", monitor("DP-3", disabled=True), monitor("HEADLESS-2") + monitor("FALLBACK")])
def test_a_closed_lid_with_no_other_screen_locks_first_and_then_goes_dark(laptop, others):
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True) + others)
    laptop.press("lid-close")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ["bombadil-lock ",
                                                         'hyprctl dispatch hl.dsp.dpms({ action = "off" })']


def test_in_safe_graphics_the_laptops_own_screen_is_not_taken_for_another_one(laptop):
    (laptop.at / "monitors").write_text(monitor("Unknown-1", focused=True))      # what simpledrm calls its only screen
    laptop.press("lid-close")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ["bombadil-lock ",
                                                         'hyprctl dispatch hl.dsp.dpms({ action = "off" })']


def test_it_goes_dark_without_a_password_and_when_hyprland_does_not_say_what_screens_there_are(laptop):
    laptop.fail("bombadil-lock", 3)
    laptop.press("lid-close")
    assert asked(laptop, "hyprctl")[-1] == 'hyprctl dispatch hl.dsp.dpms({ action = "off" })' and laptop.shown == []


def test_a_lid_that_opens_always_lights_the_screen_and_reads_the_config_again_only_for_a_screen_that_was_off(laptop):
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True))
    laptop.press("lid-open")
    assert asked(laptop, "hyprctl") == ['hyprctl dispatch hl.dsp.dpms({ action = "on" })']
    (laptop.at / "log").unlink()
    (laptop.at / "monitors").write_text(monitor("eDP-1", disabled=True) + monitor("DP-3", focused=True))
    (laptop.at / "monitors-after-reload").write_text(monitor("eDP-1") + monitor("DP-3", focused=True))
    laptop.press("lid-open")
    # A reload, not a rule of its own: it brings the screen back as the config (the person's lines too) has it.
    assert asked(laptop, "hyprctl") == ["hyprctl reload", 'hyprctl dispatch hl.dsp.dpms({ action = "on" })']


def test_a_lid_that_opens_gets_its_screen_back_when_hyprland_does_not_say_and_when_the_config_has_a_mistake(laptop):
    # Nothing is known to be on (a computer that just woke answers late): it is not left at "the picture on", which does
    # nothing for a screen that is turned off.
    laptop.press("lid-open")
    assert asked(laptop, "hyprctl") == ["hyprctl reload", 'hyprctl dispatch hl.dsp.dpms({ action = "on" })']
    # Hyprland 0.57.2 keeps every rule it had when the person's file does not parse (CConfigManager::reload).
    (laptop.at / "log").unlink()
    (laptop.at / "monitors").write_text(monitor("eDP-1", disabled=True) + monitor("FALLBACK", focused=True))
    laptop.press("lid-open")
    assert asked(laptop, "hyprctl") == ["hyprctl reload", 'hyprctl -r eval hl.monitor({ output = "eDP-1", disabled = false })',
                                        'hyprctl dispatch hl.dsp.dpms({ action = "on" })']


def test_a_lid_opened_while_it_is_still_closing_ends_lit(laptop):
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True))
    (laptop.bin / "bombadil-lock").write_text('#!/bin/bash\necho "bombadil-lock $*" >>"$FAKE/log"\nsleep 0.6\n')
    closing = laptop.start("lid-close")
    deadline = time.monotonic() + 10
    while "bombadil-lock " not in laptop.log:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    laptop.press("lid-open")
    closing.communicate(timeout=10)
    assert asked(laptop, "hyprctl") == ['hyprctl dispatch hl.dsp.dpms({ action = "off" })',
                                        'hyprctl dispatch hl.dsp.dpms({ action = "on" })']


def test_a_dock_that_comes_when_the_lid_is_closed_already_takes_over_from_the_inner_screen(laptop):
    (laptop.at / "lid").write_text("true\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True) + monitor("DP-3"))
    laptop.press("screens-changed")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ['hyprctl -r eval hl.monitor({ output = "eDP-1", disabled = true })']
    # Turning it off is a screen that went, so this runs again: it is off, and that is the end of it.
    (laptop.at / "log").unlink()
    (laptop.at / "monitors").write_text(monitor("eDP-1", disabled=True) + monitor("DP-3", focused=True))
    laptop.press("screens-changed")
    assert asked(laptop, "hyprctl", "bombadil-lock") == []


@pytest.mark.parametrize("left", ["", monitor("FALLBACK", focused=True)])
def test_a_dock_that_goes_while_the_lid_is_closed_leaves_a_locked_desk(laptop, left):
    (laptop.at / "lid").write_text("true\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", disabled=True) + left)
    laptop.press("screens-changed")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ["bombadil-lock "]


@pytest.mark.parametrize("lid", ["false", None])
@pytest.mark.parametrize("screens", [monitor("eDP-1", focused=True) + monitor("DP-3"), monitor("eDP-1", disabled=True)])
def test_with_the_lid_open_or_unknown_a_screen_that_comes_or_goes_changes_nothing(laptop, lid, screens):
    if lid:
        (laptop.at / "lid").write_text(lid + "\n")
    (laptop.at / "monitors").write_text(screens)
    laptop.press("screens-changed")
    assert asked(laptop, "hyprctl", "bombadil-lock") == []


def test_a_screen_that_comes_with_only_the_inner_one_under_a_closed_lid_changes_nothing(laptop):
    # (every start says a screen came; a start has its own look at the lid, lid-check)
    (laptop.at / "lid").write_text("true\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True))
    laptop.press("screens-changed")
    assert asked(laptop, "hyprctl", "bombadil-lock") == []


def test_a_start_under_a_closed_lid_locks_the_desk_and_leaves_the_screen_lit(laptop):
    # (plugged in, the laptop stays awake like this; a lid that says closed while open would never light a dark screen)
    (laptop.at / "lid").write_text("true\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True))
    laptop.press("lid-check")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ["bombadil-lock "]


def test_a_start_under_a_closed_lid_with_a_dock_turns_the_inner_screen_off(laptop):
    (laptop.at / "lid").write_text("true\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True) + monitor("DP-3"))
    laptop.press("lid-check")
    assert asked(laptop, "hyprctl", "bombadil-lock") == ['hyprctl -r eval hl.monitor({ output = "eDP-1", disabled = true })']


@pytest.mark.parametrize("lid", ["false", None])
def test_a_start_with_the_lid_open_or_unknown_locks_nothing(laptop, lid):
    if lid:
        (laptop.at / "lid").write_text(lid + "\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True))
    laptop.press("lid-check")
    assert asked(laptop, "hyprctl", "bombadil-lock") == []


def test_the_lid_that_opens_is_not_undone_by_the_screen_it_brings_back(laptop):
    """The inner screen coming back is a screen that came: that run waits until the lid's own is done, and only then
    looks whether the lid is closed."""
    (laptop.at / "lid").write_text("true\n")
    (laptop.at / "monitors").write_text(monitor("eDP-1", focused=True) + monitor("DP-3"))
    run = laptop.run_dir / "bombadil"
    run.mkdir()
    with (run / "key-lid.lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        late = laptop.start("screens-changed")
        time.sleep(0.5)
        assert laptop.log == []
        (laptop.at / "lid").write_text("false\n")
    late.communicate(timeout=10)
    assert late.returncode == 0 and asked(laptop, "hyprctl", "bombadil-lock") == []


# -- the script itself --

def test_an_action_it_does_not_know_is_an_error_and_runs_nothing(laptop):
    laptop.press("explode", rc=2)
    laptop.press(rc=2)
    assert laptop.log == []


def test_the_script_can_run_and_parses():
    assert stat.S_IMODE(KEY.stat().st_mode) == 0o755
    subprocess.run(["bash", "-n", str(KEY)], check=True)


# -- Bombadil's part of the Hyprland config, run --

HL = """
seen = { monitor = {}, env = {}, bind = {}, exec = {}, config = {}, start = {}, on = {} }
local function call(path)
    return setmetatable({}, {
        __index = function(_, k) return call(path .. "." .. k) end,
        __call = function(_, a) return { path = path, arg = a } end,
    })
end
hl = setmetatable({
    dsp = call("dsp"),
    monitor = function(t) table.insert(seen.monitor, t) end,
    env = function(k, v) seen.env[k] = v end,
    bind = function(keys, what, opts) table.insert(seen.bind, { keys = keys, what = what, opts = opts or {} }) end,
    config = function(t) table.insert(seen.config, t) end,
    exec_cmd = function(c) table.insert(seen.exec, c) end,
    on = function(name, f)
        if name == "hyprland.start" then table.insert(seen.start, f) else seen.on[name] = f end
    end,
}, { __index = function() return function() return {} end end })
"""


def plain(value):
    """A Lua table as a dict or a list."""
    if hasattr(value, "items"):
        d = {k: plain(v) for k, v in value.items()}
        return [d[i] for i in range(1, len(d) + 1)] if d and set(d) == set(range(1, len(d) + 1)) else d
    return value


@pytest.fixture
def hyprland(tmp_path, monkeypatch):
    lupa = pytest.importorskip("lupa.lua54")
    monkeypatch.setenv("BOMBADIL_SYS", str(tmp_path / "sys"))
    monkeypatch.setenv("BOMBADIL_CONFIG", str(tmp_path / "config"))     # (the screen sizes a person chose)
    monkeypatch.delenv("AQ_DRM_DEVICES", raising=False)

    def run(before=""):
        lua = lupa.LuaRuntime()
        lua.execute(HL + before)
        lua.execute(LUA.read_text())
        lua.execute("for _, f in ipairs(seen.start) do f() end")
        # What else it listens to, and what it runs then.
        lua.execute("for name, f in pairs(seen.on) do local n = #seen.exec; f(hl.get_monitors()[1] or {})"
                    " seen.on[name] = #seen.exec > n and table.remove(seen.exec) or '' assert(#seen.exec == n) end")
        seen = {k: plain(v) for k, v in lua.globals().seen.items()}
        # Where foot finds Bombadil's settings is set on every computer. It is kept apart, so that the tests of the
        # graphics cards go on saying that nothing else is set.
        seen["xdg"] = seen["env"].pop("XDG_CONFIG_DIRS", None) if isinstance(seen["env"], dict) else None
        return seen
    return run


def card(tmp_path, n, driver, panels=(), pci=True):
    base = tmp_path / "sys" / "class" / "drm" / f"card{n}"
    (base / "device").mkdir(parents=True)
    (base / "device" / "uevent").write_text(f"DRIVER={driver}\nPCI_CLASS=30000\n" + ("PCI_ID=10DE:2504\n" if pci else ""))
    for name, status in panels:
        (base.parent / f"card{n}-{name}").mkdir()
        (base.parent / f"card{n}-{name}" / "status").write_text(status + "\n")


NVIDIA = {"LIBVA_DRIVER_NAME": "nvidia", "__GLX_VENDOR_LIBRARY_NAME": "nvidia"}


def test_nvidias_two_lines_are_set_when_it_is_the_only_card(hyprland, tmp_path):
    assert hyprland()["env"] == {}                        # nothing in /sys: nothing set, and the config still runs
    card(tmp_path, 1, "nvidia", [("HDMI-A-1", "connected")])
    card(tmp_path, 2, "evdi", pci=False)                  # (a screen on a USB adapter is not another graphics card)
    assert hyprland()["env"] == NVIDIA


@pytest.mark.parametrize("driver", ["nouveau", "i915", "amdgpu", "virtio-pci"])
def test_any_other_driver_gets_nothing(hyprland, tmp_path, driver):
    card(tmp_path, 0, driver, [("eDP-1", "connected")])
    assert hyprland()["env"] == {}


@pytest.mark.parametrize("driver", ["i915", "xe", "amdgpu"])
def test_beside_an_intel_or_amd_chip_nothing_is_set_and_hyprland_picks_the_card(hyprland, tmp_path, driver):
    card(tmp_path, 0, "nvidia", [("eDP-2", "disconnected"), ("HDMI-A-1", "connected")])
    card(tmp_path, 1, driver, [("eDP-1", "connected")])
    assert hyprland()["env"] == {}


def test_a_laptop_switched_to_its_nvidia_card_is_left_alone(hyprland, tmp_path):
    card(tmp_path, 0, "nvidia", [("eDP-1", "connected")])
    card(tmp_path, 1, "amdgpu", [("eDP-2", "disconnected")])
    assert hyprland()["env"] == {}


def test_when_both_cards_say_they_have_the_laptops_screen_the_chips_one_comes_first(hyprland, tmp_path, monkeypatch):
    # aquamarine would take the first on the PCI bus, and the NVIDIA one usually is.
    card(tmp_path, 0, "nvidia", [("eDP-1", "connected")])
    card(tmp_path, 1, "i915", [("eDP-2", "connected")])
    assert hyprland()["env"] == {"AQ_DRM_DEVICES": "/dev/dri/card1:/dev/dri/card0"}
    monkeypatch.setenv("AQ_DRM_DEVICES", "/dev/dri/card0")          # the person's own choice stands
    assert hyprland()["env"] == {}


@pytest.mark.parametrize("before", ["io = nil", "io.open = function() error('no') end", "os.getenv = nil",
                                    "hl.env = function() error('no') end"])
def test_a_lua_without_files_or_env_still_gives_a_whole_desktop(hyprland, tmp_path, before):
    card(tmp_path, 0, "nvidia")
    seen = hyprland(before)
    assert seen["env"] == {} and len(seen["bind"]) > 20 and len(seen["monitor"]) == 2 and seen["exec"]


def test_the_terminal_is_told_where_bombadils_settings_are_and_the_systems_folders_stay(hyprland, monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_DIRS", raising=False)
    assert hyprland()["xdg"] == "/usr/share/bombadil/share/xdg:/etc/xdg"
    monkeypatch.setenv("XDG_CONFIG_DIRS", "/opt/acme:/etc/xdg")
    assert hyprland()["xdg"] == "/usr/share/bombadil/share/xdg:/opt/acme:/etc/xdg"
    monkeypatch.setenv("XDG_CONFIG_DIRS", "/usr/share/bombadil/share/xdg:/etc/xdg")     # the config read again
    assert hyprland()["xdg"] is None


def test_screens_get_a_scale_that_fits_them_and_the_virtual_one_keeps_its_own(hyprland):
    everything, virtual = hyprland()["monitor"]
    assert everything == {"output": "", "mode": "preferred", "position": "auto", "scale": "auto"}
    assert virtual["output"] == "Virtual-1" and virtual["scale"] == 1


def test_the_touchpad_scrolls_with_the_fingers_and_taps_and_a_crashed_lock_can_come_back(hyprland):
    config = {}
    for part in hyprland()["config"]:
        config.update(part)
    assert config["input"]["touchpad"] == {"natural_scroll": True, "tap_to_click": True, "disable_while_typing": True}
    assert config["misc"]["allow_session_lock_restore"] is True and config["misc"]["key_press_enables_dpms"] is True
    # Hyprland opens no window of its own: no news after an update of it, and no request for a donation.
    assert config["ecosystem"] == {"no_update_news": True, "no_donation_nag": True}


def key_binds(seen):
    """{keys: (the action, locked, repeating)} for the binds that run bombadil-key."""
    return {b["keys"]: (b["what"]["arg"].split()[1], b["opts"].get("locked", False), b["opts"].get("repeating", False))
            for b in seen["bind"] if b["what"]["path"] == "dsp.exec_cmd"
            and str(b["what"]["arg"]).startswith("bombadil-key ")}


def test_every_key_does_its_thing_and_the_ones_you_need_blind_work_on_the_lock_screen(hyprland):
    seen = hyprland()
    assert key_binds(seen) == {
        "XF86AudioRaiseVolume": ("volume-up", True, True),
        "XF86AudioLowerVolume": ("volume-down", True, True),
        "XF86AudioMute": ("mute", True, False),
        "XF86AudioMicMute": ("mic-mute", True, False),
        "XF86MonBrightnessUp": ("brightness-up", True, True),
        "XF86MonBrightnessDown": ("brightness-down", True, True),
        "XF86AudioPlay": ("play", True, False),
        "XF86AudioPause": ("play", True, False),
        "XF86AudioNext": ("next", True, False),
        "XF86AudioPrev": ("previous", True, False),
        "Print": ("screenshot", False, False),
        "SUPER + L": ("lock", False, False),
        # Hyprland 0.57 fires switch:on:NAME and switch:off:NAME, with the name libinput gives (onSwitchOnEvent).
        "switch:on:Lid Switch": ("lid-close", True, False),
        "switch:off:Lid Switch": ("lid-open", True, False),
    }
    keys = [b["keys"].lower() for b in seen["bind"]]
    assert len(keys) == len(set(keys))                    # no key means two things
    # Every action has a key, and every key an action the script knows.
    script = KEY.read_text()
    known = set(re.findall(r"^    ([a-z-]+(?: \| [a-z-]+)*)\)", script[script.index("# -- the keys"):], re.MULTILINE))
    known = {a for group in known for a in group.split(" | ")}
    assert {a for a, _, _ in key_binds(seen).values()} | {"screens-changed", "lid-check"} == known


def test_a_start_looks_once_for_a_lid_that_is_closed_already(hyprland):
    assert hyprland()["exec"].count("bombadil-key lid-check") == 1


def test_a_screen_that_comes_or_goes_is_looked_at_for_a_closed_lid(hyprland):
    # (names of Hyprland 0.57's events, src/config/lua/LuaEventHandler.cpp; it refuses one it does not know)
    assert hyprland()["on"] == {"monitor.added": "bombadil-key screens-changed",
                                "monitor.removed": "bombadil-key screens-changed", "config.reloaded": ""}


@pytest.mark.parametrize("screen, one", [
    ("physical_width = 0, physical_height = 0, height = 1080, scale = 2", True),         # a projector
    ("physical_width = 160, physical_height = 90, height = 1080, scale = 2", True),      # a television
    ("physical_width = 160, physical_height = 90, height = 2160, scale = 2", False),     # a 4K one
    ("physical_width = 302, physical_height = 189, height = 1600, scale = 2", False),    # a laptop's own dense screen
    ("physical_width = 0, physical_height = 0, height = 1080, scale = 1.25", False),     # the person's own number
])
def test_a_screen_that_says_no_size_is_not_taken_for_a_dense_one(hyprland, screen, one):
    """Hyprland's "auto" divides by the size a screen reports (getDefaultScale), so none at all comes out as 2."""
    seen = hyprland("hl.get_monitors = function() return {{ name = 'HDMI-A-1', %s }} end" % screen)
    # (once when it is plugged in, once when the config is read again)
    assert seen["monitor"][2:] == ([{"output": "HDMI-A-1", "scale": 1}] * 2 if one else [])


def chosen(tmp_path, text):
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "screens.lua").write_text(text)


def test_a_screen_size_chosen_on_the_card_is_applied_and_left_alone(tmp_path, hyprland):
    chosen(tmp_path, 'return {\n  ["eDP-1"] = 1.5,\n  ["DP-3"] = 2,\n}\n')
    # (a projector that says no size would be given 1; its chosen size stays)
    seen = hyprland("hl.get_monitors = function() return {{ name = 'DP-3', physical_width = 0, physical_height = 0,"
                    " height = 1080, scale = 2 }} end")
    # (only the size: a mode or a place a screen has from the rules above stays)
    assert sorted(seen["monitor"][2:], key=lambda m: m["output"]) == [
        {"output": "DP-3", "scale": 2}, {"output": "eDP-1", "scale": 1.5}]


@pytest.mark.parametrize("text", [
    "return {\n", "os.exit()", "return 3", 'return { ["eDP-1"] = "large" }', 'return { ["eDP-1"] = 9 }',
    'return { ["eDP-1\\"); os.exit()"] = 2 }', ""])
def test_a_screens_file_that_says_something_else_changes_nothing(tmp_path, hyprland, text):
    chosen(tmp_path, text)
    assert len(hyprland()["monitor"]) == 2      # the two rules Bombadil always has


def test_the_session_locks_before_the_bar_and_no_failure_keeps_the_bar_away(hyprland, tmp_path):
    first, idle = hyprland()["exec"][:2]
    # (stopped first: systemd starts the bar again by itself every second until it finds the new desktop)
    assert first.index("--no-block stop bombadil-shell") < first.index("import-environment") < first.index(
        "bombadil-lock --again") < first.index("restart bombadil-agentd bombadil-shell")
    assert "bombadil-shell" not in idle and "restart bombadil-idle.service" in idle
    # Run for real: whatever the lock does (is missing, fails, hangs) and whatever systemd says of the environment, the
    # bar is started after it.
    bin_ = tmp_path / "session"
    bin_.mkdir()
    (bin_ / "systemctl").write_text('#!/bin/bash\necho "systemctl $*" >>"$LOG"\n[[ $* == *import* || $* == *stop* ]] && exit 1\nexit 0\n')
    (bin_ / "systemctl").chmod(0o755)
    # Only what the hook calls, and a runtime folder of its own: on a computer with Bombadil the real bombadil-lock is
    # in /usr/bin, and run from here it wrote into the running desktop's state.
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("sh", "rm", "timeout", "sleep"):
        (tools / name).symlink_to(shutil.which(name))
    env = {"PATH": f"{bin_}:{tools}", "LOG": str(tmp_path / "log"), "XDG_RUNTIME_DIR": str(tmp_path / "run")}
    for lock in (None, "exit 4", "exec sleep 60"):
        if lock:
            (bin_ / "bombadil-lock").write_text(f'#!/bin/bash\necho "lock $*" >>"$LOG"\n{lock}\n')
            (bin_ / "bombadil-lock").chmod(0o755)
        (tmp_path / "log").write_text("")
        subprocess.run(["sh", "-c", re.sub(r"timeout \d+", "timeout 1", first)], env=env, capture_output=True, timeout=20,
                       check=False)
        lines = (tmp_path / "log").read_text().splitlines()
        assert lines == ["systemctl --user --no-block stop bombadil-shell", "systemctl --user import-environment", *(["lock --again"] if lock else []),
                         "systemctl --user restart bombadil-agentd bombadil-shell"]
    # After a crash of Hyprland (run-hyprland's mark) the daemon that stayed is not restarted under its turn.
    mark = tmp_path / "run/bombadil/after-crash"
    mark.parent.mkdir(parents=True)
    mark.write_text("1\n")
    (mark.parent / "starts").write_text("1\n")   # run-hyprland's count of starts that have not come up
    (tmp_path / "log").write_text("")
    subprocess.run(["sh", "-c", re.sub(r"timeout \d+", "timeout 1", first)],
                   env={**env, "XDG_RUNTIME_DIR": str(tmp_path / "run")}, capture_output=True, timeout=20, check=False)
    assert (tmp_path / "log").read_text().splitlines()[-2:] == ["systemctl --user start bombadil-agentd",
                                                                "systemctl --user restart bombadil-shell"]
    assert not mark.exists() and not (mark.parent / "starts").exists()
    assert int(re.search(r"timeout (\d+) bombadil-lock", first).group(1)) <= 10
