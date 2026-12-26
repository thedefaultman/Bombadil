"""Lock, idle and sleep: bombadil-lock and bombadil-sleep (packaging/bombadil/root/usr/bin) and share/lock/screen run
for real against made-up systemctl, hyprctl, passwd and the rest, and the files that hyprlock, hypridle, systemd, polkit
and PAM read. What holds sleep off while something works is tests/test_awake.py."""

import os
import re
import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / "packaging" / "bombadil" / "root"
LOCK = PAYLOAD / "usr/bin/bombadil-lock"
SLEEP = PAYLOAD / "usr/bin/bombadil-sleep"
SHARE = ROOT / "share" / "lock"
NO_PASSWORD = 'Set a password first: type "set a password".\n'

# Every program the scripts run, in one: it notes what it was asked in $FAKE/log and does about what the real one does.
# The lock unit is up while $FAKE/active is there.
FAKE = r"""#!/bin/bash
name=${0##*/}
echo "$name $*" >>"$FAKE/log"
[[ -e $FAKE/fail-$name ]] && exit "$(<"$FAKE/fail-$name")"
case $name in
    id) echo someone ;;
    passwd) [[ $1 == -S && $2 == someone && -e $FAKE/passwd ]] && cat "$FAKE/passwd" || exit 1 ;;
    sudo) [[ $1 == -n ]] && shift; exec "$@" ;;
    getent) [[ -e $FAKE/shadow ]] && cat "$FAKE/shadow" || exit 2 ;;
    hyprctl)
        # -i 0: the one that runs, whatever this session was told.
        # (the real one writes its errors to standard output)
        [[ -e $FAKE/stale && $1 != -i ]] && { echo "Couldn't connect to /run/user/1000/hypr/a_1_2/.socket.sock. (4)"; exit 4; }
        [[ $1 == -i ]] && shift 2
        case $1 in
            locked)
                [[ -e $FAKE/mute ]] && { echo "no such instance"; exit 1; }
                [[ -e $FAKE/locked ]] && echo true || echo false ;;
            monitors) [[ -e $FAKE/monitors ]] && cat "$FAKE/monitors" ;;
        esac ;;
    systemctl)
        case "$*" in
            "--user is-active"*) [[ -e $FAKE/active ]]; exit ;;
            "--user show"*"-P NRestarts bombadil-idle.service") cat "$FAKE/idle-restarts" 2>/dev/null || echo 0 ;;
            "--user show"*)
                [[ -e $FAKE/active ]] && echo ActiveState=active || echo ActiveState=activating
                echo "NRestarts=$(cat "$FAKE/restarts" 2>/dev/null || echo 0)" ;;
            "--user start bombadil-lock.service" | "--user restart bombadil-lock.service")
                [[ -e $FAKE/broken ]] || touch "$FAKE/active" "$FAKE/locked" ;;
            "suspend"*)
                echo "refused: ${SUDO_USER:-}" >&2
                [[ -e $FAKE/refuse ]] && exit 1
                echo "$*" >>"$FAKE/slept" ;;
        esac ;;
    busctl) echo "s \"$(cat "$FAKE/held" 2>/dev/null)\"" ;;
    playerctl) cat "$FAKE/playing" 2>/dev/null || { echo "No players found" >&2; exit 1; } ;;
    brightnessctl) for a in "$@"; do [[ $a == --device=* ]] && dev=${a#*=}; done
        [[ -e $FAKE/slow-light && ${*: -1} == "$(<"$FAKE/slow-light")" ]] && sleep 0.5
        echo "${*: -1}" >"$BOMBADIL_SYS/class/backlight/$dev/brightness" ;;
esac
exit 0
"""
PROGRAMS = ("id", "passwd", "sudo", "getent", "hyprctl", "systemctl", "hyprlock", "busctl", "playerctl",
            "brightnessctl", "bombadil-lock")
# The machine's own, by name: nothing else is on the PATH, so a real hyprlock or logind is never reached.
REAL = ("bash", "awk", "cat", "flock", "grep", "mkdir", "rm", "sleep", "timeout", "touch")


def monitor(name, mode="1920x1200", scale="1.00", transform=0):
    """A screen as `hyprctl monitors` prints it (Hyprland 0.57.2, src/ipc/s1/Commands.cpp)."""
    return (f"Monitor {name} (ID 0):\n\t{mode}@60.00200 at 0x0\n\tdescription: Somebody (scale: 9)\n\tmake: X\n"
            f"\tactive workspace: 1 (1)\n\tscale: {scale}\n\ttransform: {transform}\n\tfocused: yes\n\n")


class Machine:
    def __init__(self, tmp_path):
        self.at, self.sys, self.run_dir = tmp_path / "fake", tmp_path / "sys", tmp_path / "run"
        self.bin = tmp_path / "bin"
        for d in (self.at, self.sys, self.run_dir, self.bin):
            d.mkdir()
        for name in REAL:
            (self.bin / name).symlink_to(shutil.which(name, path="/usr/bin:/bin"))
        for name in PROGRAMS:
            (self.bin / name).write_text(FAKE)
            (self.bin / name).chmod(0o755)
        self.set("passwd", "someone P 2026-01-01 -1 -1 -1 -1\n")
        self.env = {"PATH": str(self.bin), "XDG_RUNTIME_DIR": str(self.run_dir), "FAKE": str(self.at),
                    "BOMBADIL_SYS": str(self.sys), "BOMBADIL_SHARE": str(ROOT), "BOMBADIL_LIVE": "0"}

    def set(self, name, text=""):
        (self.at / name).write_text(text)

    def drop(self, name):
        (self.at / name).unlink(missing_ok=True)

    def __contains__(self, name):
        return (self.at / name).exists()

    def run(self, script, *args, rc=0):
        p = subprocess.run(["/bin/bash", str(script), *args], env=self.env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=30, check=False)
        assert p.returncode == rc, (p.returncode, p.stdout, p.stderr, self.log)
        return p

    def lock(self, *args, rc=0):
        return self.run(LOCK, *args, rc=rc)

    @property
    def log(self):
        path = self.at / "log"
        return path.read_text().splitlines() if path.exists() else []

    def told(self, start):
        return [line for line in self.log if line.startswith(start)]

    @property
    def lock_jobs(self):
        return [ln.split()[2] for ln in self.log
                if re.fullmatch(r"systemctl --user (start|restart|stop) bombadil-lock.service", ln)]

    # -- the desktop --

    def desktop(self, name, up=True):
        """A Hyprland of that name, as its own file has it (Compositor.cpp, createLockFile); one that crashed leaves it."""
        at = self.run_dir / "hypr" / name
        at.mkdir(parents=True, exist_ok=True)
        if up:
            pid = os.getpid()
        else:
            gone = subprocess.Popen(["true"])
            gone.wait()
            pid = gone.pid
        (at / "hyprland.lock").write_text(f"{pid}\nwayland-1\n")

    @property
    def seen(self):
        return (self.run_dir / "bombadil/desktop-started").read_text().strip()

    # -- the power --

    def supply(self, name, **values):
        dev = self.sys / "class/power_supply" / name
        dev.mkdir(parents=True, exist_ok=True)
        for key, value in values.items():
            (dev / key).write_text(f"{value}\n")

    def on_battery(self):
        self.supply("BAT0", type="Battery", status="Discharging", scope="System")
        self.supply("AC", type="Mains", online=0)

    def light(self, name, now, most):
        dev = self.sys / "class/backlight" / name
        dev.mkdir(parents=True)
        (dev / "brightness").write_text(f"{now}\n")
        (dev / "max_brightness").write_text(f"{most}\n")
        return dev / "brightness"


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


# -- bombadil-lock -----------------------------------------------------------------------------------------------------

def test_lock_starts_the_unit_and_returns_when_the_screen_is_locked(machine):
    assert machine.lock().stdout == ""
    assert "locked" in machine and machine.lock_jobs == ["start"]
    # Already locked: nothing is started or asked again, not even whether there is a password.
    machine.drop("log")
    machine.drop("passwd")
    assert machine.lock().stdout == ""
    assert machine.lock_jobs == [] and machine.told("passwd") == []


@pytest.mark.parametrize("status", ["someone NP 2026-01-01 -1 -1 -1 -1", "someone L 2026-01-01 -1 -1 -1 -1",
                                    "someone LK 2026-01-01 0 99999 7 -1"])
def test_without_a_password_nothing_locks_and_the_words_say_what_to_do(machine, status):
    machine.set("passwd", status + "\n")
    assert machine.lock(rc=3).stdout == NO_PASSWORD
    assert machine.lock_jobs == []


def test_no_hyprlock_says_so(machine):
    (machine.bin / "hyprlock").unlink()
    said = machine.lock(rc=4).stdout
    assert said.count("\n") == 1 and "hyprlock" in said and machine.lock_jobs == []


@pytest.mark.parametrize("shadow, state", [
    ("someone:$y$j9T$abc:20000::::::\n", 0),
    ("someone::20000::::::\n", 1),
    ("someone:!:20000::::::\n", 1),
    ("someone:!$y$j9T$abc:20000::::::\n", 1),
    ("someone:!*:20000::::::\n", 1),
    ("someone:*:20000::::::\n", 1),
    ("somebody else entirely\n", 2),
    (None, 2)])
def test_a_passwd_that_does_not_answer_leaves_the_hash_to_say_it(machine, shadow, state):
    machine.drop("passwd")
    if shadow is not None:
        machine.set("shadow", shadow)
    p = machine.lock("--has-password", rc=state)
    assert (p.stdout, p.stderr) == ("", "")
    assert machine.told("sudo") == ["sudo -n getent shadow someone"], "sudo must never ask for a password"


@pytest.mark.parametrize("status, state", [("P", 0), ("PS", 0), ("NP", 1), ("L", 1)])
def test_has_password_goes_by_passwd_and_is_quiet(machine, status, state):
    machine.set("passwd", f"someone {status} 2026-01-01 -1 -1 -1 -1\n")
    p = machine.lock("--has-password", rc=state)
    assert (p.stdout, p.stderr) == ("", "") and machine.told("sudo") == []


def test_what_cannot_be_read_never_locks_anybody_out(machine):
    machine.drop("passwd")
    said = machine.lock(rc=5).stdout
    assert said.count("\n") == 1 and "not locked" in said
    assert machine.lock_jobs == []


def test_a_lock_screen_that_does_not_come_up_is_said_and_stopped(machine):
    # hyprlock crashes at once, every time, and Hyprland says the session is open. Left alone, the unit would lock the
    # screen by itself whenever a later try works.
    machine.set("broken")
    machine.set("restarts", "7")
    said = machine.lock(rc=1).stdout
    assert "not locked" in said and machine.lock_jobs == ["start", "stop"]


def test_a_locked_screen_with_nobody_drawing_on_it_keeps_its_tries(machine):
    # The locker is gone but Hyprland holds the lock: every further try is the only way back in.
    machine.set("broken")
    machine.set("locked")
    machine.set("restarts", "7")
    machine.lock()
    assert machine.lock_jobs == ["start"]


def test_a_hyprland_that_does_not_say_leaves_it_to_the_unit(machine):
    machine.set("mute")
    machine.lock()
    machine.drop("active")
    machine.set("broken")
    machine.set("restarts", "7")
    machine.lock(rc=1)
    assert "stop" not in machine.lock_jobs, "it may well be locked"


def test_again_does_nothing_at_the_first_start_and_locks_at_the_next(machine):
    machine.lock("--again")
    assert machine.lock_jobs == [] and (machine.run_dir / "bombadil/desktop-started").exists()
    machine.lock("--again")
    assert machine.lock_jobs == ["restart"]
    # The new desktop already says it is locked, by this unit (it came back before this ran): leave it.
    machine.lock("--again")
    assert machine.lock_jobs == ["restart"]
    # The unit is up, but holds on to the desktop that is gone.
    machine.drop("locked")
    machine.lock("--again")
    assert machine.lock_jobs == ["restart", "restart"]


@pytest.mark.parametrize("status", ["someone NP 2026-01-01", ""])
def test_again_without_a_password_is_quiet(machine, status):
    machine.lock("--again")
    machine.set("passwd", status)
    p = machine.lock("--again")
    assert (p.stdout, p.stderr) == ("", "") and machine.lock_jobs == []


def test_a_desktop_that_crashed_under_hypridle_comes_back_locked(machine):
    # start-hyprland starts Hyprland again without its config, so no --again runs; systemd starts hypridle again.
    machine.desktop("abc_1_2")
    machine.env["HYPRLAND_INSTANCE_SIGNATURE"] = "abc_1_2"
    machine.lock("--again")
    machine.desktop("abc_1_2", up=False)
    machine.lock("--came-back")
    assert machine.lock_jobs == [], "started by the desktop, not by systemd"
    machine.set("idle-restarts", "1")
    machine.lock("--came-back")
    assert machine.lock_jobs == ["start"], "also before the new one is up: the unit keeps trying"
    # The lock screen itself (the unit's command) notes for which desktop it is. Opened with the password, it stays open.
    machine.desktop("abc_3_4")
    machine.lock("--screen")
    assert machine.seen == "abc_3_4"
    for name in ("active", "locked"):
        machine.drop(name)
    machine.set("idle-restarts", "2")
    machine.lock("--came-back")
    assert machine.lock_jobs == ["start"]


def test_a_desktop_that_needs_seconds_to_come_back_is_locked_too(machine):
    # Until it is there every lock screen ends at once, and the unit waits longer before each further try.
    (machine.run_dir / "bombadil").mkdir()
    (machine.run_dir / "bombadil/desktop-started").write_text("abc_1_2\n")
    machine.desktop("abc_1_2", up=False)
    for name, text in (("idle-restarts", "1"), ("stale", ""), ("mute", ""), ("broken", ""), ("restarts", "5")):
        machine.set(name, text)

    def there():
        machine.drop("broken")
        machine.drop("mute")

    threading.Timer(3.3, there).start()
    machine.lock("--came-back")
    assert machine.lock_jobs == ["start"] and "locked" in machine


def test_what_hyprctl_says_about_a_desktop_that_is_gone_is_no_answer(machine):
    machine.set("stale")
    machine.set("broken")
    machine.set("restarts", "7")
    machine.lock(rc=1)
    assert machine.lock_jobs == ["start", "stop"], "the one that runs said the screen is open"


@pytest.mark.parametrize("named", [True, False])
def test_a_hypridle_that_keeps_ending_by_itself_does_not_lock_anybody_out(machine, named):
    # An update can leave a hypridle that does not start. systemd tries it every few seconds, and each try would lock the
    # desk in front of the person who works at it.
    machine.desktop("abc_1_2")
    if named:
        machine.env["HYPRLAND_INSTANCE_SIGNATURE"] = "abc_1_2"
    machine.lock("--again")
    machine.set("idle-restarts", "7")
    machine.lock("--came-back")
    assert machine.lock_jobs == []


def test_a_desktop_without_its_config_takes_the_lock_screen_back(machine):
    # Such a Hyprland (0.57.2, SessionLockManager.cpp: "Cannot re-lock") refuses a second lock screen, and after a crash
    # while it was locked the first one too: the right password would never be asked for again.
    machine.set("stale")
    machine.lock("--screen")
    allow = "eval hl.config({ misc = { allow_session_lock_restore = true } })"
    asked = [ln for ln in machine.log if ln.startswith("hyprlock") or "eval" in ln]
    assert asked[:2] == [f"hyprctl {allow}", f"hyprctl -i 0 {allow}"] and asked[2].startswith("hyprlock --config ")
    assert not (machine.run_dir / "bombadil/desktop-started").exists(), "the first --again of a boot must stay the first"


def test_an_unknown_option_does_nothing(machine):
    p = machine.lock("--lock", rc=2)
    assert p.stdout == "" and "no such option" in p.stderr and machine.lock_jobs == []


# -- the size of things ------------------------------------------------------------------------------------------------

def blocks(text):
    """[(block, {key: value})] of a hyprlang file."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if m := re.fullmatch(r"([a-z-]+) \{", line):
            out.append((m[1], {}))
        elif m := re.fullmatch(r"([a-z:_-]+) =\s*(.*)", line):
            out[-1][1][m[1]] = m[2]
    return out


def screen_conf(machine):
    """What `--screen` handed hyprlock."""
    machine.lock("--screen")
    path = machine.told("hyprlock")[-1].removeprefix("hyprlock --config ")
    return Path(path), blocks(Path(path).read_text())


def test_on_a_dense_screen_everything_is_as_large_as_the_desktop(machine):
    machine.set("monitors", monitor("eDP-1", "2880x1800", "1.50"))
    path, got = screen_conf(machine)
    assert path == machine.run_dir / "bombadil/hyprlock.conf"
    was = blocks((SHARE / "hyprlock.conf").read_text())
    assert [name for name, _ in got] == [name for name, _ in was]
    scaled = 0
    for (name, new), (_, old) in zip(got, was, strict=True):
        for key, value in old.items():
            if key in ("size", "position", "font_size", "outline_thickness"):
                scaled += 1
                assert new[key] == ", ".join(str(round(int(n) * 1.5)) for n in value.split(", ")), (name, key)
                assert "." not in new[key], "hyprlock refuses a font size that is not whole"
            else:
                assert new[key] == value, (name, key)
    assert scaled >= 7


def test_at_scale_one_the_file_is_what_it_was(machine):
    machine.set("monitors", monitor("eDP-1"))
    path, got = screen_conf(machine)
    assert got == blocks((SHARE / "hyprlock.conf").read_text())
    assert path.read_text() == (SHARE / "hyprlock.conf").read_text().replace("monitor =\n", "monitor = \n")


def test_the_field_fits_a_small_screen(machine):
    machine.set("monitors", monitor("eDP-1", "1366x768", "1.60"))
    field = dict(screen_conf(machine)[1])["input-field"]
    assert field["size"] == f"{1366 - round(28 * 1.6)}, {round(48 * 1.6)}"
    # A turned screen is as wide as it was high.
    machine.set("monitors", monitor("DP-1", "1920x800", "1.00", transform=1))
    assert dict(screen_conf(machine)[1])["input-field"]["size"] == "772, 48"


def test_two_screens_of_one_scale_share_the_blocks_and_two_scales_get_their_own(machine):
    laptop = monitor("eDP-1", scale="2.00", mode="3840x2400")
    machine.set("monitors", laptop + monitor("DP-1", scale="2.00", mode="3840x2160"))
    got = screen_conf(machine)[1]
    assert {b.get("monitor") for name, b in got if name == "label"} == {""}
    machine.set("monitors", laptop + monitor("DP-1", scale="1.00"))
    got = screen_conf(machine)[1]
    for name in ("background", "image", "label", "input-field"):
        assert [b["monitor"] for n, b in got if n == name] == ["eDP-1", "DP-1"], name
    assert [b["size"] for n, b in got if n == "input-field"] == ["1792, 96", "896, 48"]
    assert [n for n, _ in got].count("general") == 1 and [n for n, _ in got].count("auth") == 1


@pytest.mark.parametrize("monitors", [None, "", "Monitor eDP-1 (ID 0):\n\tscale: nonsense\n\ttransform: 0\n"])
def test_when_the_screens_cannot_be_asked_the_lock_still_comes(machine, monitors):
    if monitors is not None:
        machine.set("monitors", monitors)
    assert screen_conf(machine)[0] == SHARE / "hyprlock.conf"


def test_after_a_crash_the_hyprland_that_runs_is_asked(machine):
    machine.set("stale")
    machine.set("monitors", monitor("eDP-1", "2880x1800", "2.00"))
    assert dict(screen_conf(machine)[1])["image"]["size"] == "128"


# -- how it looks ------------------------------------------------------------------------------------------------------

def test_the_lock_screen_wears_the_desktops_colours_and_never_shows_the_desk():
    theme = (ROOT / "share/qml/Bombadil/Theme.qml").read_text()
    text = (SHARE / "hyprlock.conf").read_text()
    conf = dict(blocks(text))
    colours = set(re.findall(r"#([0-9a-f]{6})", theme.lower()))
    used = re.findall(r"rgb\((\w+)\)", text) + re.findall(r'foreground="##(\w+)"', text)
    assert len(used) >= 9 and [c for c in used if c not in colours] == []
    assert conf["background"]["color"] == "rgb(101214)" and "path" not in conf["background"] and "blur" not in text
    assert conf["general"]["disable_screencopy"] == "true" and conf["animations"]["enabled"] == "false"
    assert conf["input-field"]["placeholder_text"].endswith(">Type your password.</span>")
    assert conf["label"]["font_family"] == conf["input-field"]["font_family"] == "Inter"
    # The words a person reads: no dash, no exclamation mark, no please.
    assert not re.search(r"[!—–]|please", conf["input-field"]["fail_text"], re.IGNORECASE)
    # The same keys are other letters on another layout.
    assert conf["input-field"]["fail_text"].endswith(" Keyboard: $LAYOUT")


def test_the_field_is_the_pill_in_the_pills_place():
    field = dict(blocks((SHARE / "hyprlock.conf").read_text()))["input-field"]
    edge = int(field["outline_thickness"])      # (drawn outside the size)
    width, height = map(int, field["size"].split(", "))
    theme = (ROOT / "share/qml/Bombadil/Theme.qml").read_text()
    assert width + 2 * edge == int(re.search(r"pillMaxWidth: (\d+)", theme)[1])
    assert field["position"] == f"0, {12 + edge}" and height + 2 * edge == 52
    assert (field["halign"], field["valign"], field["rounding"]) == ("center", "bottom", "-1")


def test_the_mark_is_a_picture_hyprlock_can_read():
    # hyprlock reads png, jpg and webp, no svg. Made from the brand's: rsvg-convert -h 128 docs/brand/bombadil-mark.svg
    path = dict(blocks((SHARE / "hyprlock.conf").read_text()))["image"]["path"]
    assert path == "/usr/share/bombadil/share/lock/mark.png"
    data = (SHARE / "mark.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and int.from_bytes(data[20:24], "big") == 128


# -- a wrong password --------------------------------------------------------------------------------------------------

def test_three_wrong_passwords_do_not_shut_a_person_out():
    module = dict(blocks((SHARE / "hyprlock.conf").read_text()))["auth"]["pam:module"]
    lines = [ln.split() for ln in (PAYLOAD / "etc/pam.d" / module).read_text().splitlines() if not ln.startswith("#")]
    assert ["auth", "required", "pam_unix.so", "nullok"] in lines, "a password taken away meanwhile must open it"
    # pam_faillock (through login or system-auth) refuses the right password too, for ten minutes.
    assert {ln[2] for ln in lines} == {"pam_unix.so"} and {ln[1] for ln in lines} == {"required"}


# -- the units ---------------------------------------------------------------------------------------------------------

def unit(path):
    out = {}
    for line in (PAYLOAD / path).read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            out.setdefault(key, []).append(value)
    return out


def test_the_mark_and_the_clock_do_not_get_lost_on_a_busy_machine():
    # hyprlock 0.9.8, CAsyncResourceManager::enqueue: the work goes to the other thread before anybody listens for its
    # end. Counted with hyprlock on a busy machine: a part missing in 10 locks of 30 without this line, in none with it.
    assert unit("usr/lib/systemd/user/bombadil-lock.service")["CPUSchedulingPolicy"] == ["batch"]


def test_a_lock_screen_that_crashes_comes_back_and_one_that_was_opened_does_not():
    path = "usr/lib/systemd/user/bombadil-lock.service"
    u = unit(path)
    assert u["ExecStart"] == ["/usr/bin/bombadil-lock --screen"]
    # Always would put the lock back up after the right password.
    assert u["Restart"] == ["on-failure"] and u["StartLimitIntervalSec"] == ["0"]
    # systemd takes these for a clean end, and they leave a locked screen with no field.
    assert u["RestartForceExitStatus"] == ["SIGTERM SIGINT SIGHUP SIGPIPE"]
    assert "[Install]" not in (PAYLOAD / path).read_text().splitlines()


def test_hypridle_runs_bombadils_config_and_gives_the_light_back():
    path = "usr/lib/systemd/user/bombadil-idle.service"
    u = unit(path)
    assert u["ExecStart"] == ["/usr/bin/bombadil-idle"]
    assert u["ExecStartPre"] == ["-/usr/bin/bombadil-lock --came-back"]
    assert u["ExecStopPost"] == ["-/usr/bin/bash /usr/share/bombadil/share/lock/screen undim"]
    assert u["Restart"] == ["on-failure"] and u["StartLimitIntervalSec"] == ["0"]
    assert "[Install]" not in (PAYLOAD / path).read_text().splitlines()


def test_the_scripts_are_executable_and_pass_shellcheck():
    scripts = [LOCK, SLEEP, SHARE / "screen", PAYLOAD / "usr/bin/bombadil-idle"]
    for script in scripts:
        assert script.stat().st_mode & stat.S_IXUSR, script.name
        subprocess.run(["bash", "-n", str(script)], check=True)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", *map(str, scripts)], check=True)


# -- idle --------------------------------------------------------------------------------------------------------------

def listeners():
    return {int(b["timeout"]): b for name, b in blocks((SHARE / "hypridle.conf").read_text()) if name == "listener"}


def test_the_times_and_what_happens_at_them():
    screen = "bash /usr/share/bombadil/share/lock/screen"
    found = listeners()
    assert sorted(found) == [60, 300, 600, 630, 1200]
    assert (found[300]["on-timeout"], found[300]["on-resume"]) == (f"{screen} dim", f"{screen} undim")
    assert found[600]["on-timeout"] == "bombadil-lock"
    assert (found[630]["on-timeout"], found[630]["on-resume"]) == (f"{screen} off", f"{screen} on")
    assert found[1200]["on-timeout"] == "bombadil-sleep --idle"
    # Asked again while it is not time: a laptop whose work ends at night must still sleep then.
    assert found[1200]["condition_cmd"] == "bombadil-sleep --due" and int(found[1200]["condition_retry"]) == 60


def idle_config(tmp_path, chosen=None, runtime=True):
    """bombadil-idle run for real with a hypridle that only says what config it got: that config's listeners."""
    bin_, config, run = tmp_path / "bin", tmp_path / "config", tmp_path / "run"
    bin_.mkdir(parents=True, exist_ok=True)
    config.mkdir(parents=True, exist_ok=True)
    (bin_ / "hypridle").write_text('#!/bin/bash\ncat "$2"\n')
    (bin_ / "hypridle").chmod(0o755)
    if chosen is not None:
        (config / "idle.conf").write_text(chosen)
    script = tmp_path / "bombadil-idle"
    script.write_text((PAYLOAD / "usr/bin/bombadil-idle").read_text().replace("/usr/bin/hypridle", str(bin_ / "hypridle")))
    script.chmod(0o755)
    env = {"PATH": os.environ["PATH"], "BOMBADIL_SHARE": str(ROOT), "BOMBADIL_CONFIG": str(config),
           **({"XDG_RUNTIME_DIR": str(run)} if runtime else {})}
    said = subprocess.run([str(script)], env=env, capture_output=True, text=True, check=True).stdout
    return {int(b["timeout"]): b for name, b in blocks(said) if name == "listener"}, blocks(said)


def test_the_time_before_sleep_is_the_persons_and_the_rest_stays(tmp_path):
    own = listeners()
    assert idle_config(tmp_path / "a")[0] == own                        # nothing chosen: the config as it is
    assert idle_config(tmp_path / "b", "sleep_after_minutes=20\n")[0] == own
    found, everything = idle_config(tmp_path / "c", "# mine\nsleep_after_minutes=10\n")
    assert sorted(found) == [60, 300, 600, 630]    # 10 minutes is when it locks: one block each, two at 600
    sleeps = [b for name, b in everything if name == "listener" and b["on-timeout"] == "bombadil-sleep --idle"]
    assert [b["timeout"] for b in sleeps] == ["600"] and sleeps[0]["condition_cmd"] == "bombadil-sleep --due"
    assert idle_config(tmp_path / "d", "sleep_after_minutes=60\n")[0][3600]["on-timeout"] == "bombadil-sleep --idle"
    never, everything = idle_config(tmp_path / "e", "sleep_after_minutes=0\n")
    assert sorted(never) == [60, 300, 600, 630]
    assert not any(b.get("on-timeout") == "bombadil-sleep --idle" for _, b in everything)
    assert dict(everything)["general"] == dict(blocks((SHARE / "hypridle.conf").read_text()))["general"]


def test_a_choice_that_cannot_be_read_leaves_the_config_as_it_is(tmp_path):
    own = listeners()
    for n, text in enumerate(("sleep_after_minutes=soon\n", "sleep_after_minutes=99999\n", "")):
        assert idle_config(tmp_path / str(n), text)[0] == own
    assert idle_config(tmp_path / "no-runtime", "sleep_after_minutes=10\n", runtime=False)[0] == own


def test_a_video_holds_everything_off_except_the_dark_behind_a_lock():
    for at, block in listeners().items():
        assert ("ignore_inhibit" in block) == (at == 60), at
    assert listeners()[60]["condition_cmd"] == "systemctl --user is-active --quiet bombadil-lock.service"


def test_every_sleep_locks_first_and_waits_for_the_lock():
    general = dict(blocks((SHARE / "hypridle.conf").read_text()))["general"]
    assert general["lock_cmd"] == general["before_sleep_cmd"] == "bombadil-lock"
    assert general["inhibit_sleep"] == "3"
    assert general["after_sleep_cmd"] == "bash /usr/share/bombadil/share/lock/screen woke"


def test_dim_and_back_to_exactly_what_it_was(machine):
    panel, second = machine.light("intel_backlight", 13371, 19200), machine.light("acpi_video0", 3, 100)
    machine.run(SHARE / "screen", "dim")
    assert panel.read_text() == "1920\n" and second.read_text() == "3\n", "what is darker already is left alone"
    # hypridle can say it twice; the dim light (which this driver rounded) is not what it was.
    panel.write_text("1925\n")
    machine.run(SHARE / "screen", "dim")
    machine.run(SHARE / "screen", "undim")
    assert panel.read_text() == "13371\n" and second.read_text() == "3\n"
    machine.drop("log")
    machine.run(SHARE / "screen", "undim")
    assert machine.log == [], "nothing was dimmed, so nothing is given back"
    assert machine.run(SHARE / "screen", "dim") and panel.read_text() == "1920\n"


def test_a_key_while_the_light_goes_down_still_brings_it_back(machine):
    panel = machine.light("panel", 700, 1000)
    machine.set("slow-light", "100")
    dim = subprocess.Popen(["/bin/bash", str(SHARE / "screen"), "dim"], env=machine.env)
    while not machine.told("brightnessctl"):
        time.sleep(0.01)
    machine.run(SHARE / "screen", "undim")
    dim.wait()
    assert panel.read_text() == "700\n" and not (machine.run_dir / "bombadil/dimmed").exists()


def test_dim_leaves_a_little_light_and_only_touches_the_backlight(machine):
    panel = machine.light("panel", 7, 7)
    machine.run(SHARE / "screen", "dim")
    assert panel.read_text() == "1\n"
    assert machine.told("brightnessctl") == ["brightnessctl --quiet --class=backlight --device=panel set 1"]


def test_a_light_that_cannot_be_given_back_is_not_taken(machine):
    panel = machine.light("panel", 700, 700)
    (machine.run_dir / "bombadil").write_text("in the way")
    machine.run(SHARE / "screen", "dim")
    assert panel.read_text() == "700\n"


def test_a_machine_without_a_backlight_is_not_dimmed(machine):
    machine.run(SHARE / "screen", "dim")
    machine.run(SHARE / "screen", "undim")
    assert machine.log == [] and not (machine.run_dir / "bombadil/dimmed").exists()


def test_the_picture_goes_off_and_on_and_a_wake_starts_the_count_again(machine):
    machine.run(SHARE / "screen", "off")
    machine.run(SHARE / "screen", "on")
    assert machine.log == ['hyprctl dispatch hl.dsp.dpms({ action = "off" })',
                           'hyprctl dispatch hl.dsp.dpms({ action = "on" })']
    machine.drop("log")
    machine.run(SHARE / "screen", "woke")
    assert machine.log == ['hyprctl dispatch hl.dsp.dpms({ action = "on" })',
                           "systemctl --user --no-block restart bombadil-idle.service"]
    machine.run(SHARE / "screen", "brighter", rc=2)
    # After a crash the session names a Hyprland that is gone: the one that runs is asked.
    machine.drop("log")
    machine.set("stale")
    machine.run(SHARE / "screen", "off")
    assert machine.log[-1] == 'hyprctl -i 0 dispatch hl.dsp.dpms({ action = "off" })'


# -- sleep -------------------------------------------------------------------------------------------------------------

def slept(machine):
    path = machine.at / "slept"
    return path.read_text().splitlines() if path.exists() else []


def test_sleep_now_locks_and_sleeps_whatever_holds_it_off(machine):
    machine.set("held", "sleep:handle-lid-switch")
    assert machine.run(SLEEP).stdout == ""
    assert slept(machine) == ["suspend --check-inhibitors=no"]
    order = [ln.split()[0] for ln in machine.log if ln.split()[0] in ("bombadil-lock", "systemctl", "sudo")]
    assert order == ["bombadil-lock", "systemctl"]


def test_no_password_does_not_stop_a_sleep(machine):
    machine.set("fail-bombadil-lock", "3")
    machine.run(SLEEP)
    assert len(slept(machine)) == 1


def test_sleep_goes_through_sudo_where_the_person_may_not_and_says_when_nothing_helped(machine):
    machine.set("refuse")
    p = machine.run(SLEEP, rc=1)
    assert p.stdout == "This computer did not go to sleep.\n" and "refused" in p.stderr
    assert machine.told("sudo") == ["sudo -n systemctl suspend --check-inhibitors=no"]


def test_idle_sleeps_on_battery_with_the_check(machine):
    machine.on_battery()
    machine.run(SLEEP, "--due")
    assert slept(machine) == []
    machine.run(SLEEP, "--idle")
    assert slept(machine) == ["suspend"], "whatever took hold a moment ago must still be able to refuse it"
    machine.set("refuse")
    p = machine.run(SLEEP, "--idle", rc=1)
    assert (p.stdout, p.stderr) == ("", "") and machine.told("sudo") == []


def not_yet(machine):
    machine.run(SLEEP, "--due", rc=1)
    machine.run(SLEEP, "--idle", rc=1)
    assert slept(machine) == []


def test_idle_waits_for_external_power_to_go(machine):
    machine.on_battery()
    machine.supply("AC", online=1)
    not_yet(machine)
    machine.supply("AC", online=0)
    machine.supply("usb", type="USB", online=1, scope="System")
    not_yet(machine)


@pytest.mark.parametrize("held, sleeps", [("sleep", False), ("sleep:handle-lid-switch", False),
                                          ("shutdown:sleep:idle", False), ("", True), ("handle-lid-switch", True)])
def test_idle_waits_for_whatever_holds_sleep_off(machine, held, sleeps):
    machine.on_battery()
    machine.set("held", held)
    if sleeps:
        machine.run(SLEEP, "--due")
    else:
        not_yet(machine)


def test_idle_does_not_sleep_when_logind_cannot_be_asked(machine):
    machine.on_battery()
    machine.set("fail-busctl", "1")
    not_yet(machine)


@pytest.mark.parametrize("status, sleeps", [("Playing\n", False), ("Paused\nPlaying\n", False), ("Paused\n", True)])
def test_idle_waits_for_music(machine, status, sleeps):
    machine.on_battery()
    machine.set("playing", status)
    if sleeps:
        machine.run(SLEEP, "--due")
    else:
        not_yet(machine)


def test_the_live_stick_and_a_machine_without_a_battery_never_sleep_by_themselves(machine):
    # 0 and not 1: hypridle asks once and not every minute for ever.
    machine.run(SLEEP, "--due")
    machine.run(SLEEP, "--idle")
    machine.on_battery()
    machine.env["BOMBADIL_LIVE"] = "1"
    machine.run(SLEEP, "--due")
    machine.run(SLEEP, "--idle")
    assert slept(machine) == []
    # A person who asks for it gets it there too.
    machine.run(SLEEP)
    assert len(slept(machine)) == 1


@pytest.mark.parametrize("source, held", [
    ("packaging/bombadil/root/usr/bin/bombadil-install", r"local what=(\S+)"),
    ("src/bombadil/updates/run.py", r"systemd-inhibit --what=(\S+)"),
])
def test_nobody_puts_the_computer_to_sleep_while_bombadil_or_an_update_is_being_installed(machine, source, held):
    """What installs holds the sleep key itself; the word and the button say so, and nothing locks."""
    what = re.search(held, (ROOT / source).read_text()).group(1)
    assert {"sleep", "handle-power-key", "handle-lid-switch"} <= set(what.split(":"))
    assert "handle-suspend-key" in what.split(":")
    machine.set("held", what)
    assert "stays awake" in machine.run(SLEEP, rc=1).stdout
    assert slept(machine) == [] and machine.lock_jobs == []
    # A logind that does not say is no reason to refuse a person.
    machine.set("fail-busctl", "1")
    machine.run(SLEEP)
    assert len(slept(machine)) == 1


def test_sleep_knows_its_options(machine):
    assert "no such option" in machine.run(SLEEP, "now", rc=2).stderr
    assert slept(machine) == []


# -- logind and polkit -------------------------------------------------------------------------------------------------

def test_the_lid_and_the_power_button():
    conf = unit("usr/lib/systemd/logind.conf.d/50-bombadil.conf")
    assert conf["HandleLidSwitch"] == ["suspend"]
    # Plugged in, a closed laptop keeps running: whoever is connected to it keeps the connection, whatever agentd holds.
    assert conf["HandleLidSwitchExternalPower"] == ["ignore"]
    assert conf["HandleLidSwitchDocked"] == ["ignore"]
    # Only `handle-lid-switch`, which awake.py holds on external power, keeps a closed laptop awake; `sleep` does not.
    assert conf["LidSwitchIgnoreInhibited"] == ["yes"]
    assert conf["HandlePowerKey"] == ["suspend"] and conf["HandlePowerKeyLongPress"] == ["poweroff"]
    assert conf["PowerKeyIgnoreInhibited"] == conf["SuspendKeyIgnoreInhibited"] == ["yes"]


def test_unplugging_has_logind_look_at_a_closed_lid_again():
    # logind does not watch the power supply, so without this a closed laptop taken off its charger stays awake.
    lines = [line for line in (PAYLOAD / "usr/lib/udev/rules.d/80-bombadil-lid-power.rules").read_text().splitlines()
             if line and not line.startswith("#")]
    [rule] = lines
    assert rule.startswith('SUBSYSTEM=="power_supply", ACTION=="change", RUN+="/usr/bin/busctl ')
    assert rule.endswith('org.freedesktop.login1.Manager OnExternalPower"')


@pytest.mark.parametrize("virtual", [True, False])
def test_the_power_button_of_a_virtual_machine_powers_it_off(tmp_path, virtual):
    # QEMU's system_powerdown is that button: scripts/wsl-vm.sh stops the machine with it and then kills QEMU.
    [line] = unit("usr/lib/systemd/system/systemd-logind.service.d/50-bombadil.conf")["ExecStartPre"]
    assert line.startswith("-/usr/bin/sh -c '"), "logind must start whatever comes of it"
    script = line.removeprefix("-/usr/bin/sh -c '").removesuffix("'").replace("\\\\", "\\")
    assert "'" not in script and "%" not in script and "$" not in script, "systemd would read it otherwise"
    detect = tmp_path / "systemd-detect-virt"
    detect.write_text(f"#!/bin/sh\n[ \"$1\" = --vm ] || exit 9\nexit {0 if virtual else 1}\n")
    detect.chmod(0o755)
    subprocess.run(["sh", "-c", script.replace("/run/", f"{tmp_path}/run/")],
                   env={"PATH": f"{tmp_path}:{os.environ['PATH']}"}, check=virtual)
    made = tmp_path / "run/systemd/logind.conf.d/60-bombadil-vm.conf"
    assert made.exists() == virtual
    if virtual:
        assert made.read_text() == "[Login]\nHandlePowerKey=poweroff\n"
        assert made.name > "50-bombadil.conf", "logind reads them by name, the last one wins"


def test_only_sleep_is_let_through_and_only_for_who_is_there():
    text = (PAYLOAD / "usr/share/polkit-1/rules.d/50-bombadil.rules").read_text()
    assert re.findall(r'action\.id == "([^"]+)"', text) == ["org.freedesktop.login1.suspend-ignore-inhibit"]
    assert 'subject.user == "root" || (subject.local && subject.active)' in text
    assert text.count("polkit.Result.YES") == 1
