"""The registry of promises and watchers: the unit files it writes, the checks they run, what comes true and when.

systemd is a stand-in here, except that a check really runs (bin/bombadil-check is what a unit runs, and what the
first look runs). The same things on a real systemd: tests/standing/on_systemd.py."""

import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import pytest

from bombadil import paths, standing
from bombadil.standing import Firing, Item, Standing, StandingError

CHECK = Path(__file__).resolve().parents[1] / "bin" / "bombadil-check"
NOON = datetime(2026, 3, 10, 12, 0).timestamp()      # a Tuesday


class Clock:
    def __init__(self, t=NOON):
        self.t = t

    def __call__(self):
        return self.t


class Systemd:
    """Stands in for systemctl, and runs what `systemd-run --wait` is given."""

    def __init__(self):
        self.calls = []
        self.enabled = set()
        self.refuse = {}         # verb -> what systemctl says instead of doing it
        self.timers = []

    def __call__(self, argv, **kw):
        assert kw.get("check") is False and kw.get("timeout")
        self.calls.append(list(argv))
        if argv[0] == "systemd-run":
            return subprocess.run(argv[argv.index(str(CHECK)):], capture_output=True, text=True, timeout=40, check=False)
        assert argv[:2] == ["systemctl", "--user"]
        verb, names = argv[2], [a for a in argv[3:] if not a.startswith("-")]
        if verb in self.refuse:
            return subprocess.CompletedProcess(argv, 1, "", self.refuse[verb] + "\n")
        if verb == "enable":
            self.enabled |= set(names)
        elif verb == "disable":
            self.enabled -= set(names)
        elif verb == "list-timers":
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.timers), "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    def verbs(self):
        return [c[2] for c in self.calls if c[0] == "systemctl"]


@pytest.fixture
def kept(home):
    s = Standing(runner=Systemd(), clock_=Clock())
    s.sd = s._run
    return s


def look(s, name):
    """One look, as the unit makes it: True when the user would be told, and then `due` is there."""
    had = (s.folder(name) / "due").exists()
    r = subprocess.run(command(s, name), check=False)
    assert r.returncode in (0, 1)
    due = s.folder(name) / "due"
    assert due.exists() is (had or r.returncode == 0)
    if r.returncode == 0:
        assert s.fired(name)
        due.write_text(f"{int(s.now())}\n")       # the look goes by the real clock
    return r.returncode == 0


def command(s, name, key="ExecCondition"):
    """What the unit runs, as systemd reads it."""
    line = next(x for x in unit(s, name).splitlines() if x.startswith(f"{key}=") and "bombadil-check" in x)
    return [w.replace("%%", "%").replace("$$", "$") for w in shlex.split(line.partition("=")[2])]


def unit(s, name, ext="service"):
    return (s.units / f"bombadil-{name}.{ext}").read_text(encoding="utf-8")


# -- a time --

@pytest.mark.parametrize("text, want", [
    ("17:00", datetime(2026, 3, 10, 17, 0)),
    ("9:30", datetime(2026, 3, 11, 9, 30)),               # past today: the next one
    ("12:00", datetime(2026, 3, 11, 12, 0)),
    ("2026-12-31 09:00", datetime(2026, 12, 31, 9, 0)),
    ("2026-12-31T09:00:30", datetime(2026, 12, 31, 9, 0, 30)),
    ("+90m", datetime(2026, 3, 10, 13, 30)),
    ("+ 2 hours", datetime(2026, 3, 10, 14, 0)),
    ("+3d", datetime(2026, 3, 13, 12, 0)),
])
def test_a_time_is_read_the_ways_it_is_written(text, want):
    assert standing.parse_at(text, NOON) == want.timestamp()


@pytest.mark.parametrize("text, words", [
    ("2026-03-10 11:00", "11:00 is already past"), ("2026-03-08 11:00", "Sun 11:00 is already past"),
    ("25:00", "not a time of day"), ("tomorrow", "cannot read the time"), ("", "cannot read the time"),
    (None, "cannot read the time"), ("+999999d", "two years"), ("2100-01-01", "two years"),
])
def test_a_time_that_makes_no_sense_is_said_plainly(text, words):
    with pytest.raises(StandingError, match=words):
        standing.parse_at(text, NOON)


def test_a_promise_for_a_time_is_two_units_and_a_folder(kept):
    item = kept.add("promise", "Call the dentist", "Time to call the dentist.", at="17:00",
                    words="remind me at five to call the dentist", turn=7).item
    assert item.name == "promise-call-the-dentist"
    timer = unit(kept, item.name, "timer")
    due = int(datetime(2026, 3, 10, 17, 0).timestamp())
    assert f"OnCalendar=@{due}\n" in timer
    assert "Persistent=yes\n" in timer            # one that went by while the machine was off is caught up with
    assert "WantedBy=timers.target" in timer
    service = unit(kept, item.name)
    assert f'ExecStart="{CHECK.parent}/bombadil" autopilot fire promise-call-the-dentist\n' in service
    assert "ExecCondition" not in service         # nothing to look at: the time is all
    assert "NoNewPrivileges=yes" in service
    assert kept.sd.enabled == {"bombadil-promise-call-the-dentist.timer"}
    assert not (kept.units / "bombadil-promise-call-the-dentist.path").exists()
    # The unit file is the registry: a second one reads the same item back.
    again = Standing(runner=kept.sd, clock_=kept.now).get(item.name)
    assert again == item
    assert (again.words, again.turn, again.due) == ("remind me at five to call the dentist", 7, due)


def test_units_are_not_writable_by_others(kept):
    old = os.umask(0)
    try:
        item = kept.add("promise", "Tea", "Tea is ready", check="exit 1").item
    finally:
        os.umask(old)
    for f in kept.units.glob("bombadil-*"):
        assert f.stat().st_mode & 0o777 == 0o644
    assert (kept.folder(item.name) / "check").stat().st_mode & 0o777 == 0o700


def test_words_cannot_write_a_line_of_their_own_into_a_unit(kept):
    nasty = 'x\nExecStart=/bin/evil\n[Service]\r\nExecStartPre=/bin/evil \\'
    item = kept.add("watch", nasty + " %h $HOME", nasty + " {out}", check="exit 1", words=nasty, run="echo hi\\").item
    service = unit(kept, item.name)
    lines = service.splitlines()
    assert [x for x in lines if x.startswith("ExecStart")] == [x for x in lines if "autopilot fire" in x]
    assert not any(x.startswith("ExecStartPre") for x in lines)
    assert [x for x in lines if x.startswith("[")] == ["[Unit]", "[Service]", "[X-Bombadil]"]
    assert not any(x.endswith("\\") for x in lines)
    assert "%%h" in next(x for x in lines if x.startswith("Description="))
    assert kept.get(item.name).run == "echo hi\\"
    assert kept.get(item.name).say.endswith("\\ {out}")


def test_two_with_one_title_get_two_names(kept):
    names = [kept.add("promise", "Call home", "Call home", at=t).item.name for t in ("17:00", "18:00", "19:00")]
    assert names == ["promise-call-home", "promise-call-home-2", "promise-call-home-3"]
    assert standing.slug_of("¿Qué? 日本") == "que"
    assert standing.slug_of("日本") == "item"
    assert len(standing.slug_of("a very long title " * 9)) <= standing.MAX_SLUG


@pytest.mark.parametrize("kind, args, words", [
    ("promise", {"title": "", "at": "17:00"}, "short name"),
    ("promise", {"title": "x"}, "Say when"),
    ("promise", {"title": "x", "at": "17:00", "check": "true"}, "not both"),
    ("watch", {"title": "x", "at": "17:00"}, "make a promise"),
    ("watch", {"title": "x"}, "Say when"),
    ("watch", {"title": "x", "path": "Downloads"}, "not a full path"),
    ("watch", {"title": "x", "path": "/tmp/a\nb"}, "cannot be watched"),
    ("watch", {"title": "x", "check": "true", "every": 5}, "15 seconds at the most often"),
    ("watch", {"title": "x", "check": "true", "every": "often"}, "number of seconds"),
    ("watch", {"title": "x", "check": "x" * 30_000}, "too long"),
    ("routine", {"title": "x", "check": "true"}, "a promise or a watcher"),
])
def test_what_cannot_be_kept_says_why_and_leaves_nothing(kept, kind, args, words):
    with pytest.raises(StandingError, match=words):
        kept.add(kind, args.pop("title"), "say", **args)
    assert kept.items() == []
    assert not list(kept.units.glob("*")) and not list(kept.state.glob("*"))


def test_systemd_saying_no_leaves_nothing_behind(kept):
    kept.sd.refuse["enable"] = "Unit name is not valid."
    with pytest.raises(StandingError, match="Could not keep it: Unit name is not valid"):
        kept.add("promise", "Tea", "Tea", check="exit 1")
    assert kept.items() == [] and not list(kept.units.glob("*")) and not list(kept.state.glob("*"))


def test_there_is_a_limit_and_a_watcher_is_kept_once(kept, monkeypatch):
    monkeypatch.setattr(standing, "MAX_ITEMS", 2)
    kept.add("watch", "New PDFs", "x", check="exit 1")
    with pytest.raises(StandingError, match="already a watcher called new pdfs"):
        kept.add("watch", "new pdfs", "x", check="exit 1")
    kept.add("promise", "Tea", "x", at="17:00")
    with pytest.raises(StandingError, match="2 promises and watchers"):
        kept.add("promise", "More", "x", at="17:00")


# -- the first look --

def test_a_promise_that_is_already_so_is_not_kept(kept):
    added = kept.add("promise", "The build is done", "Done", check="echo it is done")
    assert added == (None, True, "it is done")
    assert kept.items() == [] and not list(kept.state.glob("*"))


@pytest.mark.parametrize("script, words", [
    ("nosuchcommandhere", "a command in it was not found.*nosuchcommandhere"),
    ("echo oh no >&2; exit 7", r"it ended with 7 \(oh no\)"),
    ("if", "it ended with 2"),
])
def test_a_check_that_does_not_work_is_refused_while_the_agent_is_there_to_mend_it(kept, script, words):
    with pytest.raises(StandingError, match=words):
        kept.add("watch", "x", "x", check=script)
    assert kept.items() == [] and not list(kept.state.glob("*"))


def test_the_first_look_runs_as_every_later_one_will(kept):
    kept.add("promise", "Tea", "x", check="exit 1")
    argv = next(c for c in kept.sd.calls if c[0] == "systemd-run")
    from bombadil import procs
    named = next(a for a in argv if a.startswith("--unit="))[len("--unit="):]
    assert named.startswith(procs.AGENT_SCOPES)        # what the agent's script does is not the person's doing
    assert "NoNewPrivileges=yes" in argv and "--wait" in argv and "--user" in argv
    service = unit(kept, "promise-tea")
    assert f'ExecCondition="{CHECK}" "{kept.folder("promise-tea")}"' in service


# -- looking --

def test_a_promise_speaks_once_and_is_gone(kept):
    flag = paths.home() / "flag"
    kept.add("promise", "The flag is up", "Up: {out}", check=f"[ -e {flag} ] && echo first && echo second")
    name = "promise-the-flag-is-up"
    assert not look(kept, name)
    flag.touch()
    assert look(kept, name)
    assert not look(kept, name)        # not again while nobody has read it
    assert kept.due() == [name]
    firing = kept.take(name)
    assert firing.line(NOON) == "Up: second"          # {out} is the last line it printed
    kept.done(firing)
    assert kept.items() == [] and kept.due() == [] and kept.take(name) is None
    assert not list(kept.units.glob("*")) and not list(kept.state.glob("*"))
    assert kept.sd.enabled == set()


def test_a_watcher_speaks_when_it_becomes_so_and_when_the_answer_changes(kept):
    value = paths.home() / "value"
    kept.add("watch", "The price", "Now {out}", check=f"cat {value} 2>/dev/null || exit 1", every=60)
    name = "watch-the-price"

    def told(text):
        value.write_text(text) if text is not None else value.unlink()
        if not look(kept, name):
            return None
        firing = kept.take(name)
        kept.done(firing)
        return firing.line(NOON)
    assert told("10") == "Now 10"
    assert told("10") is None
    assert told("12") == "Now 12"
    assert told(None) is None
    assert told("12") == "Now 12"      # it was not so in between
    assert kept.get(name).spoke == int(NOON)


def test_a_file_that_changes_again_is_told_again(kept):
    f = paths.home() / "notes"
    old(f, 90)
    kept.add("watch", "The notes", "{out} changed", path=str(f))
    for ago in (80, 70, 60):
        old(f, ago)
        assert look(kept, "watch-the-notes")
        kept.done(kept.take("watch-the-notes"))
        assert not look(kept, "watch-the-notes")


def test_only_the_files_that_were_meant(kept):
    folder = paths.home() / "Downloads"
    folder.mkdir()
    old(folder / "old.pdf")
    item = kept.add("watch", "New PDFs", "{out} landed", path="~/Downloads/*.pdf").item
    assert f"PathChanged={folder}\n" in unit(kept, item.name, "path")       # systemd watches the folder
    old(folder / "photo.jpg")
    assert not look(kept, item.name)
    old(folder / "NEW [1] +(x).PDF")
    assert look(kept, item.name)
    assert kept.take(item.name).line(NOON) == "NEW [1] +(x).PDF landed"
    kept.done(kept.take(item.name))
    one = kept.add("watch", "Scans", "{out}", path=f"{folder}/scan[1]?.pdf").item
    old(folder / "scan1x.pdf")
    assert not look(kept, one.name)
    old(folder / "scan[1]x.pdf")
    assert look(kept, one.name)
    with pytest.raises(StandingError, match="Only the last part"):
        kept.add("watch", "x", "x", path="~/*/a.pdf")


def test_many_files_at_once_are_all_told(kept):
    """More than one look can carry: the rest is the next look's, and none is lost or cut in half."""
    folder = paths.home() / ("a long name for a folder " * 8).strip()
    folder.mkdir()
    kept.add("watch", "Photos", "{out}", path=str(folder))
    names = {f"holiday photo {n}.jpg" for n in range(500)}
    for n in names:
        old(folder / n)
    got = []
    while look(kept, "watch-photos"):
        firing = kept.take("watch-photos")
        got += firing.out.splitlines()
        kept.done(firing)
    assert len(got) == 500 and {Path(x).name for x in got} == names and all(x.startswith(f"{folder}/") for x in got)
    assert firing.line(NOON).endswith(" more")


def test_a_folder_that_goes_away_and_comes_back_is_not_all_new(kept):
    folder = paths.home() / "stick"
    folder.mkdir()
    old(folder / "a")
    kept.add("watch", "x", "{out}", path=str(folder))
    folder.rename(paths.home() / "away")
    assert not look(kept, "watch-x")
    (paths.home() / "away").rename(folder)
    assert not look(kept, "watch-x")


def test_a_watcher_that_is_already_so_waits_for_a_change(kept):
    value = paths.home() / "value"
    value.write_text("10")
    added = kept.add("watch", "The price", "Now {out}", check=f"cat {value}")
    assert added.already and added.out == "10"
    assert not look(kept, "watch-the-price")
    value.write_text("11")
    assert look(kept, "watch-the-price")


def old(path, seconds=60):
    """A file that was finished a while ago."""
    path.write_text("x")
    os.utime(path, (time.time() - seconds, time.time() - seconds))


def test_new_files_in_a_folder_need_no_script(kept):
    folder = paths.home() / "Down loads'"
    folder.mkdir()
    old(folder / "there before.pdf")
    kept.add("watch", "New files", "{out} landed", path=str(folder))
    name = "watch-new-files"
    assert f"PathChanged={folder}\n" in unit(kept, name, "path")
    assert "OnUnitInactiveSec=600" in unit(kept, name, "timer")       # and a slow look, for what the path misses
    assert kept.sd.enabled == {f"bombadil-{name}.path", f"bombadil-{name}.timer"}
    assert not look(kept, name)

    def told():
        if not look(kept, name):
            return None
        firing = kept.take(name)
        kept.done(firing)
        return firing.line(NOON), firing.out
    old(folder / "a b.pdf")
    assert told() == ("a b.pdf landed", f"{folder}/a b.pdf")
    old(folder / "movie.mkv.part")      # half a download is not a file yet
    assert told() is None
    for n in "cde":
        old(folder / n)
    assert told()[0] == "c and 2 more landed"
    (folder / "c").unlink()
    assert told() is None
    old(folder / "c")
    assert told()[0] == "c landed"       # it went and came back


@pytest.mark.parametrize("where, seconds", [("folder", 10), ("file", 4)])
def test_a_file_is_told_when_it_is_whole(kept, where, seconds):
    """A download that writes for a while, and stalls for longer than a moment before its end."""
    folder = paths.home() / "in"
    folder.mkdir()
    f = folder / "big.iso"
    kept.add("promise", "The ISO", "{out}", path=str(folder if where == "folder" else f))
    done = []

    def write():
        with f.open("w") as out:
            for _ in range(seconds):
                out.write("x")
                out.flush()
                time.sleep(1)
            time.sleep(4)             # nothing comes, and it is still open
            out.write("the end")
        done.append(time.monotonic())
    writer = threading.Thread(target=write)
    writer.start()
    time.sleep(0.5)
    try:
        assert look(kept, "promise-the-iso")
        assert done and time.monotonic() - done[0] < 8 and f.read_text().endswith("the end")
    finally:
        writer.join()


def test_a_date_ahead_of_the_clock_is_no_writing(kept):
    folder = paths.home() / "photos"
    folder.mkdir()
    for kind, path in (("Photos", folder), ("One", folder / "a.jpg")):
        kept.add("watch", kind, "{out}", path=str(path))
    f = folder / "a.jpg"
    f.write_text("x")
    os.utime(f, (time.time() + 10_000, time.time() + 10_000))       # a camera whose clock is ahead
    assert look(kept, "watch-photos") and look(kept, "watch-one")


def test_a_disk_that_goes_and_comes_makes_nothing_new(kept):
    """What is not mounted is an empty folder. ("/" among what was seen says that something was mounted.)"""
    folder = paths.home() / "share"
    folder.mkdir()
    old(folder / "a")
    old(folder / "b")
    kept.add("watch", "x", "{out}", path=str(folder))
    seen = kept.folder("watch-x") / "work" / "seen"
    assert seen.read_text() == "a\nb\n"
    seen.write_text("/\na\nb\n")
    (folder / "a").rename(paths.home() / "a")
    (folder / "b").rename(paths.home() / "b")
    assert not look(kept, "watch-x") and seen.read_text() == "/\na\nb\n"
    old(folder / "c")                    # put in the folder itself while the disk is away: that is news
    assert look(kept, "watch-x") and seen.read_text() == "c\n"


def test_one_file_that_goes_and_comes_as_it_was_is_no_change(kept):
    f = paths.home() / "report"
    old(f)
    kept.add("watch", "x", "{out}", path=str(f))
    f.rename(paths.home() / "away")
    assert not look(kept, "watch-x")
    (paths.home() / "away").rename(f)
    assert not look(kept, "watch-x")


def test_a_folder_of_thousands_costs_little(kept):
    folder = paths.home() / "many"
    folder.mkdir()
    for n in range(5000):
        (folder / f"{n}.jpg").touch()
    kept.add("watch", "x", "{out}", path=str(folder))
    began = time.monotonic()
    assert not look(kept, "watch-x")
    assert time.monotonic() - began < 5              # (0.3 s here; a process for each file took 8)


def test_what_changes_during_a_look_is_looked_at_again(kept):
    f = paths.home() / "build.log"
    f.write_text("going\n")
    kept.add("watch", "The build", "done", check=f"grep -q done {f}", path=str(f))
    (kept.folder("watch-the-build") / "check").write_text(
        f"#!/bin/bash\ngrep -q done {f} && exit 0\n[ -e once ] || echo done >> {f}\ntouch once\nexit 1\n")
    assert look(kept, "watch-the-build")
    # A check that changes what it watches does not go round for ever.
    (kept.folder("watch-the-build") / "due").unlink()
    (kept.folder("watch-the-build") / "check").write_text(f"#!/bin/bash\necho x >> count\necho x >> {f}\nexit 1\n")
    assert not look(kept, "watch-the-build")
    assert (kept.folder("watch-the-build") / "work" / "count").read_text() == "x\n" * 4


def test_what_lands_while_the_last_one_is_told_is_told_next(kept, tmp_path):
    """systemd starts nothing for a change while the unit runs, so the unit looks until there is nothing new."""
    folder = paths.home() / "in"
    folder.mkdir()
    name = kept.add("watch", "x", "{out}", path=str(folder)).item.name
    old(folder / "one")
    assert look(kept, name)
    old(folder / "two")
    # A bombadil that tells agentd, which takes what is due; the second time a file lands meanwhile.
    here = tmp_path / "bin"
    here.mkdir()
    (here / "bombadil-check").symlink_to(CHECK)
    due, told = kept.folder(name) / "due", tmp_path / "told"
    (here / "bombadil").write_text(
        f"#!/bin/bash\ncat '{kept.folder(name)}/said' >> '{told}'\n[ -e '{folder}/three' ] || "
        f"touch -d '1 hour ago' '{folder}/three'\nrm -f '{due}'\n")
    (here / "bombadil").chmod(0o755)
    after = command(kept, name, "ExecStart")
    assert after[-2] == "--after"
    waits = subprocess.Popen([str(here / "bombadil-check"), *after[1:]])
    time.sleep(1.2)
    assert not told.exists()                 # not before agentd has read the first
    due.unlink()
    assert waits.wait(20) == 0
    assert told.read_text().split() == [f"{folder}/two", f"{folder}/three"]
    # A promise is over once it is told, so it has no such step; and agentd starts one look when it has read the word.
    kept.add("promise", "y", "{out}", path=str(folder))
    assert "--after" not in unit(kept, "promise-y")
    old(folder / "four")
    assert look(kept, name)
    kept.sd.calls.clear()
    kept.done(kept.take(name))
    assert kept.sd.calls == [["systemctl", "--user", "start", "--no-block", f"bombadil-{name}.service"]]


def test_a_seldom_look_goes_by_the_clock_on_the_wall(kept):
    """A timer that counts seconds stands still while a laptop sleeps: "every day" would be every third."""
    name = kept.add("watch", "Version 3", "out", check="echo x >> looks; exit 1", every=86400).item.name
    timer = unit(kept, name, "timer")
    assert re.search(r"^OnCalendar=\*:\d\d$", timer, re.MULTILINE) and "OnUnitInactiveSec" not in timer
    assert command(kept, name)[1:3] == ["--every", "86400"]
    looks, looked = kept.folder(name) / "work" / "looks", kept.folder(name) / "looked"
    n = len(looks.read_text().split())
    assert not look(kept, name) and not look(kept, name) and len(looks.read_text().split()) == n + 1

    def ago(hours):
        os.utime(looked, (time.time() - hours * 3600,) * 2)
    ago(23)
    assert not look(kept, name) and len(looks.read_text().split()) == n + 1
    ago(23.9)
    assert not look(kept, name) and len(looks.read_text().split()) == n + 2
    # One that could not look tries again within the hour.
    (kept.folder(name) / "check").write_text("#!/bin/bash\necho x >> looks\nexit 9\n")
    ago(24)
    assert not look(kept, name) and not look(kept, name) and len(looks.read_text().split()) == n + 4
    # The list says when it will look, and not when the timer asks next.
    os.utime(looked, (NOON, NOON))
    kept.sd.timers = [{"next": (NOON + 1200) * 1e6, "unit": f"bombadil-{name}.timer"}]
    assert kept.next_times() == {name: NOON + 1200 + 24 * 3600}
    kept.pause(name)
    kept.resume(name)
    assert not looked.exists()
    assert "OnUnitInactiveSec=3600" in unit(kept, kept.add("watch", "y", "y", check="exit 1", every=3600).item.name,
                                            "timer")


def test_one_file_appearing_or_changing(kept):
    f = paths.home() / "x.iso"
    kept.add("promise", "The ISO", "{out} is there", path=str(f))
    assert not look(kept, "promise-the-iso")
    old(f)
    assert look(kept, "promise-the-iso")
    assert kept.take("promise-the-iso").line(NOON) == "x.iso is there"
    kept.add("watch", "The notes", "{out} changed", path=str(f))
    assert not look(kept, "watch-the-notes")
    old(f, 50)
    assert look(kept, "watch-the-notes")


def test_a_check_that_cannot_look_is_tried_quietly_and_told_once(kept):
    tool = paths.home() / "tool"
    tool.write_text("#!/bin/sh\nexit 1\n")
    tool.chmod(0o755)
    kept.add("promise", "The site is back", "Back", check=str(tool))
    name = "promise-the-site-is-back"
    tool.write_text("#!/bin/sh\necho no network >&2\nexit 6\n")
    for _ in range(5):
        assert not look(kept, name)          # offline: a laptop often is
    assert kept.get(name).failing is not None
    n, _ = (kept.folder(name) / "fails").read_text().split()
    assert n == "5"
    (kept.folder(name) / "fails").write_text(f"1 {int(time.time()) - 90_000}\n")
    assert not look(kept, name)              # a weekend with the lid shut, and two looks: that is not a day of trying
    (kept.folder(name) / "fails").write_text(f"5 {int(time.time()) - 90_000}\n")      # for more than a day
    assert look(kept, name)
    firing = kept.take(name)
    assert firing.broken == "no network"
    kept.done(firing)
    assert kept.get(name) is not None        # it goes on
    assert not look(kept, name) and kept.due() == []
    tool.write_text("#!/bin/sh\nexit 0\n")
    assert look(kept, name)
    assert kept.take(name).broken is None


def test_a_check_whose_command_went_away_is_told_after_two_looks(kept):
    tool = paths.home() / "tool"
    tool.write_text("#!/bin/sh\nexit 1\n")
    tool.chmod(0o755)
    kept.add("watch", "x", "x", check=str(tool))
    tool.unlink()
    assert not look(kept, "watch-x")
    assert look(kept, "watch-x")
    assert "tool" in kept.take("watch-x").broken


def test_a_check_prints_at_most_so_much_and_leaves_no_litter(kept):
    kept.add("watch", "Noise", "{out}", check="head -c 100000 /dev/zero | tr '\\0' x; echo; echo end; exit 1")
    (kept.folder("watch-noise") / "check").write_text(
        "#!/bin/bash\nhead -c 100000 /dev/zero | tr '\\0' x; echo; echo end\n")
    assert look(kept, "watch-noise")
    firing = kept.take("watch-noise")
    assert len(firing.out) <= standing.MAX_OUT and firing.line(NOON) == "end"
    kept.done(firing)
    assert sorted(p.name for p in kept.folder("watch-noise").iterdir()) == \
        ["check", "last.json", "said", "was", "work"]


def test_a_cut_starts_at_a_line(kept):
    kept.add("watch", "Many", "{out}", check="exit 1")
    (kept.folder("watch-many") / "check").write_text("#!/bin/bash\nfor i in {10000..30000}; do echo \"/a/$i\"; done\n")
    assert look(kept, "watch-many")
    lines = kept.take("watch-many").out.splitlines()
    assert all(len(x) == 8 for x in lines) and lines[-1] == "/a/30000" and len(lines) > 6000


def test_a_check_may_write_files_and_none_is_taken_for_ours(kept):
    page = paths.home() / "page"
    page.write_text("queued")
    kept.add("promise", "The build is done", "Done",
             check=f"for f in run paused due broken said was fails check last.json; do cp {page} $f; done; "
                   "mkdir -p sub/deep; grep -q completed run")
    name = "promise-the-build-is-done"
    assert not look(kept, name) and not kept.get(name).paused
    page.write_text("completed $(touch oops)")
    assert look(kept, name)
    firing = kept.take(name)
    assert firing.item.run == "" and firing.broken is None
    kept.done(firing)
    assert not kept.folder(name).exists()        # what it left goes with it, folders too


def test_the_command_is_kept_to_the_letter(kept):
    long = "cd /safe || exit 1\n" + "echo 'a  b\\'\r\n" * 1000 + "\trm -rf ./*  \n"
    for n, run in enumerate((long, "sed -i 's/a  b/c/' \"/home/alex/My  File\"", "printf '%s' \"$OUT\" 100%")):
        item = kept.add("watch", f"x {n}", "x", check="exit 1", run=run).item
        assert kept.get(item.name).run == run == item.run
        kept.mark_due(item.name)
        assert kept.take(item.name).item.run == run
        assert "rm -rf" not in unit(kept, item.name)
    (kept.folder("watch-x-0") / "run").write_bytes(b"\xff")
    assert kept.get("watch-x-0").run == ""


def test_what_was_found_is_safe_before_it_counts_as_seen(kept):
    """A power cut between the look and agentd: the word is on the disk, and the next look wakes agentd again."""
    flag = paths.home() / "flag"
    kept.add("watch", "The flag", "Up", check=f"[ -e {flag} ]")
    flag.touch()
    assert look(kept, "watch-the-flag")
    assert not look(kept, "watch-the-flag")
    due = kept.folder("watch-the-flag") / "due"
    os.utime(due, (time.time() - 90, time.time() - 90))
    before = (kept.folder("watch-the-flag") / "said").stat().st_mtime_ns
    assert look(kept, "watch-the-flag")                        # nobody took it
    assert (kept.folder("watch-the-flag") / "said").stat().st_mtime_ns == before      # and it did not look again


def test_the_word_of_a_check_is_not_left_twice(kept):
    kept.add("watch", "x", "x", check="exit 1")
    (kept.folder("watch-x") / "check").write_text("#!/bin/sh\nexit 0\n")
    assert look(kept, "watch-x")
    kept.done(kept.take("watch-x"))              # agentd was quicker than the unit
    assert kept.fired("watch-x") and kept.due() == []
    at = kept.add("promise", "Tea", "x", at="17:00").item.name
    assert kept.fired(at) and kept.due() == [at]


def test_nothing_is_kept_when_the_turn_ended_during_the_first_look(kept):
    asked = []

    def still():
        asked.append(len(list(kept.units.glob("*"))))
        return len(asked) < 2
    for kind in ("watch", "promise"):
        asked.clear()
        with pytest.raises(StandingError, match="turn is over"):
            kept.add(kind, "x", "x", check="exit 1", still=still)
        assert asked == [0, 0]
    assert kept.items() == [] and not list(kept.units.glob("*")) and not list(kept.state.glob("*"))


def test_a_zone_set_while_agentd_runs_is_followed(kept, monkeypatch):
    try:
        monkeypatch.setenv("TZ", "UTC")
        at = standing.parse_at("17:00", NOON)
        monkeypatch.setenv("TZ", "Asia/Tokyo")
        assert standing.parse_at("17:00", NOON) != at
        assert standing.clock(standing.parse_at("17:00", NOON), NOON).endswith("17:00")
    finally:
        monkeypatch.undo()
        time.tzset()


# -- late, and lines nobody has seen --

def test_a_promise_whose_time_went_by_says_it_is_late(kept):
    item = kept.add("promise", "Call the dentist", "Call the dentist.", at="17:00").item
    kept.now.t = item.due + 5
    kept.mark_due(item.name)
    assert kept.take(item.name).line(kept.now()) == "Call the dentist."
    kept.now.t = item.due + 3 * 3600             # it came on time, and agentd was not there to say it
    assert kept.take(item.name).line(kept.now()) == "From 17:00: Call the dentist."
    (kept.folder(item.name) / "due").unlink()
    kept.mark_due(item.name)                     # the machine was off, and the timer catches up now
    assert kept.take(item.name).line(kept.now()) == "Late, this was for 17:00: Call the dentist."
    kept.now.t = item.due + 2 * 86400
    assert kept.take(item.name).line(kept.now()) == "Late, this was for Tue 17:00: Call the dentist."


def told(kind, title, say="", at=NOON, out="", **kw):
    """An item that has come true."""
    return Firing(Item(kind, standing.slug_of(title), title, say, **kw), at, out)


def test_a_line_stays_until_it_is_put_away(kept):
    kept.keep_line(told("watch", "PDFs", "{out} landed", NOON + 5, "/x/a.pdf", path="/x"))
    kept.keep_line(told("promise", "Tea", "Tea is ready", due=NOON))
    again = Standing(runner=kept.sd, clock_=kept.now)
    lines = again.lines()
    assert list(lines) == ["promise-tea", "watch-pdfs"]          # the oldest first
    assert (lines["watch-pdfs"].text, lines["watch-pdfs"].opens) == ("a.pdf landed", "/x/a.pdf")
    again.drop_line("promise-tea")
    assert list(kept.lines()) == ["watch-pdfs"]
    kept.now.t += standing.KEEP_LINES + 10
    assert kept.lines() == {}


def test_a_line_said_again_says_when_it_is_from(kept):
    tea = kept.keep_line(told("promise", "Tea", "Tea is ready.", due=NOON))
    late = kept.keep_line(told("promise", "Call", "Call home.", NOON + 7200, due=NOON))
    pdf = kept.keep_line(told("watch", "PDFs", "{out} landed.", NOON, "/x/a.pdf", path="/x"))
    assert [x.said(NOON + 60) for x in (tea, pdf)] == ["Tea is ready.", "a.pdf landed."]
    friday = NOON + 3 * 86400
    assert [x.said(friday) for x in kept.lines().values()] == \
        ["From Tue 12:00: Tea is ready.", "From Tue 12:00: a.pdf landed.", "Late, this was for Tue 12:00: Call home."]
    assert late.said(NOON + 7200) == "Late, this was for 12:00: Call home."


def test_a_watcher_that_speaks_again_says_how_often(kept):
    for n, out in enumerate(("/x/a.pdf", "/x/b.pdf\n/x/c.pdf", "/x/d.pdf")):
        line = kept.keep_line(told("watch", "PDFs", "{out} landed.", NOON + 600 * n, out, path="/x"))
    assert line.said(NOON + 1200) == "d.pdf landed · 3 times since 12:00" and line.opens == "/x"
    assert kept.lines()["watch-pdfs"] == line
    kept.drop_line("watch-pdfs")
    line = kept.keep_line(told("watch", "PDFs", "{out} landed.", NOON, "/x/e.pdf", path="/x"))
    assert line.said(NOON) == "e.pdf landed." and line.opens == "/x/e.pdf"
    for _ in range(2):          # one file, again and again: Open is still that file
        line = kept.keep_line(told("watch", "Notes", "{out} changed", out="/x/notes", path="/x/notes"))
    assert line.opens == "/x/notes"


def test_a_name_is_not_used_again_while_its_line_waits(kept):
    kept.keep_line(told("promise", "Tea", "The first one"))
    assert kept.add("promise", "Tea", "The second one", at="17:00").item.name == "promise-tea-2"


@pytest.mark.parametrize("junk", ["", "[]", "{", '{"promise-x": 1}', '{"../x": {"text": "a", "at": 9e9}}',
                                  '{"promise-x": {"text": "a", "at": "soon"}}', '{"promise-x": {"text": 7, "at": 9e9}}'])
def test_a_spoiled_file_of_lines_is_no_lines(kept, junk):
    kept.state.mkdir(parents=True, exist_ok=True)
    (kept.state / "lines.json").write_text(junk)
    assert kept.lines() == {}


# -- pausing and stopping --

def test_a_pause_holds_and_nothing_is_looked_at(kept):
    folder = paths.home() / "in"
    folder.mkdir()
    kept.add("watch", "New files", "{out}", path=str(folder))
    name = "watch-new-files"
    assert kept.pause(name).paused
    assert kept.sd.enabled == set()
    assert Standing(runner=kept.sd, clock_=kept.now).get(name).paused
    old(folder / "while paused")
    assert not look(kept, name)
    assert not kept.resume(name).paused
    assert kept.sd.enabled == {f"bombadil-{name}.path", f"bombadil-{name}.timer"}
    assert not look(kept, name)              # what came meanwhile is not news
    old(folder / "after")
    assert look(kept, name)


def test_what_fired_as_it_was_paused_is_not_said(kept):
    kept.add("watch", "x", "x", check="exit 1")
    kept.mark_due("watch-x")
    kept.pause("watch-x")
    assert kept.take("watch-x") is None and kept.due() == []


def test_a_resume_systemd_refuses_stays_paused(kept):
    kept.add("watch", "x", "x", check="exit 1")
    kept.pause("watch-x")
    kept.sd.refuse["enable"] = "no"
    with pytest.raises(StandingError, match="Could not start x again: no"):
        kept.resume("watch-x")
    assert kept.get("watch-x").paused


def test_stopping_takes_the_units_the_folder_and_the_stamp(kept):
    kept.add("watch", "x", "x", check="exit 1")
    assert kept.remove("watch-x").title == "x"
    assert kept.items() == [] and not list(kept.units.glob("*")) and not list(kept.state.glob("*"))
    assert "clean" in kept.sd.verbs() and kept.sd.verbs()[-2:] == ["daemon-reload", "reset-failed"]
    assert kept.remove("watch-x") is None


@pytest.mark.parametrize("name", ["../../x", "job-1", "promise-", "promise-A", "watch-a/b", "", None, 7, "watch-a--b"])
def test_only_its_own_names_become_paths(kept, name):
    assert kept.get(name) is None and kept.pause(name) is None and kept.remove(name) is None
    assert not kept.mark_due(name)
    if isinstance(name, str):
        with pytest.raises(ValueError):
            kept.folder(name)


def test_other_units_are_left_alone(kept):
    kept.units.mkdir(parents=True)
    (kept.units / "bombadil-watch-notes.service").write_text("[Service]\nExecStart=/bin/true\n")   # not made by us
    (kept.units / "backup.service").write_text("[Service]\nExecStart=/bin/true\n")
    (kept.units / "bombadil-agentd.service").write_text("[X-Bombadil]\nTitle=x\n")
    assert kept.items() == []
    assert kept.remove("watch-notes") is None and (kept.units / "bombadil-watch-notes.service").exists()


def test_found_by_name_title_or_words(kept):
    kept.add("watch", "New PDFs in Downloads", "x", check="exit 1")
    kept.add("watch", "New photos", "x", check="exit 1")
    assert [i.slug for i in kept.find("new pdfs in downloads")] == ["new-pdfs-in-downloads"]
    assert [i.slug for i in kept.find("watch-new-photos")] == ["new-photos"]
    assert [i.slug for i in kept.find("pdfs")] == ["new-pdfs-in-downloads"]
    assert len(kept.find("new")) == 2 and kept.find("cats") == [] and kept.find("") == [] and kept.find("...") == []


def test_when_each_looks_next_comes_from_systemd(kept):
    kept.sd.timers = [{"next": 1_790_000_000_000_000, "unit": "bombadil-watch-x.timer"},
                      {"next": None, "unit": "bombadil-promise-y.timer"}, {"next": 5, "unit": "fstrim.timer"}, 7]
    assert kept.next_times() == {"watch-x": 1_790_000_000.0}


# -- what ships with Bombadil --

def test_an_own_watcher_fires_at_the_times_it_is_given(kept):
    meetings = kept.own("meetings", "Meeting lines", "before each meeting, no AI")
    kept.schedule(meetings, [NOON + 7200, NOON + 3600, NOON - 60])
    timer = unit(kept, "watch-meetings", "timer")
    assert [x for x in timer.splitlines() if x.startswith("OnCalendar")] == \
        [f"OnCalendar=@{int(NOON) + 3600}", f"OnCalendar=@{int(NOON) + 7200}"]
    assert "Persistent=no" in timer
    assert kept.sd.enabled == {"bombadil-watch-meetings.timer"}
    calls = len(kept.sd.calls)
    kept.schedule(meetings, [NOON + 3600, NOON + 7200])
    assert len(kept.sd.calls) == calls           # the same times: nothing to do
    kept.now.t = NOON + 3601
    kept.mark_due("watch-meetings")
    firing = kept.take("watch-meetings")
    assert firing.times == (NOON + 3600,)
    kept.done(firing)
    kept.now.t = NOON + 7201
    kept.mark_due("watch-meetings")
    assert kept.take("watch-meetings").times == (NOON + 7200,)


def test_a_time_that_has_just_come_is_not_lost_when_the_times_change(kept):
    meetings = kept.own("meetings", "Meeting lines")
    kept.schedule(meetings, [NOON + 60])
    kept.now.t = NOON + 61
    kept.mark_due("watch-meetings")
    kept.schedule(meetings, [NOON + 9000])       # the calendar was read again before agentd took it
    assert kept.take("watch-meetings").times == (NOON + 60,)


@pytest.mark.parametrize("spoke", [False, True])
def test_a_clock_that_was_ahead_and_is_set_right_loses_no_time(kept, spoke):
    meetings = kept.own("meetings", "Meeting lines", late=True)
    kept.now.t = NOON + 7200                     # a machine that starts two hours ahead, until the network says
    kept.schedule(meetings, [NOON + 7260])
    if spoke:
        kept.now.t = NOON + 7261
        kept.mark_due("watch-meetings")
        kept.done(kept.take("watch-meetings"))
    kept.now.t = NOON
    kept.schedule(meetings, [NOON + 60, NOON + 120])
    kept.now.t = NOON + 61
    kept.mark_due("watch-meetings")
    kept.schedule(meetings, [NOON + 120])        # what is planned again before agentd took it does not lose it either
    firing = kept.take("watch-meetings")
    assert firing.times == (NOON + 60,)
    kept.done(firing)
    kept.now.t = NOON + 121
    kept.mark_due("watch-meetings")
    assert kept.take("watch-meetings").times == (NOON + 120,)       # and the first one is not handed on twice


@pytest.mark.parametrize("ahead", [7200, 120, 3])
def test_a_time_a_clock_that_was_ahead_has_handed_on_comes_again(kept, ahead):
    meetings = kept.own("meetings", "Meeting lines", late=True)
    kept.schedule(meetings, [NOON + 60])

    def comes():
        kept.mark_due("watch-meetings")
        firing = kept.take("watch-meetings")
        kept.done(firing)
        return firing.times
    kept.now.t = NOON + 60                       # in the second it is for, by the wrong clock and by the right one
    assert comes() == (NOON + 60,)
    kept.now.t -= ahead
    kept.schedule(meetings, [NOON + 60])
    assert kept.get("watch-meetings").spoke <= kept.now()        # nor does the list say that it spoke in an hour
    kept.now.t = NOON + 60
    assert comes() == (NOON + 60,)
    kept.schedule(meetings, [NOON + 60])
    assert comes() == ()                         # and once


def test_a_time_on_its_way_is_not_lost_when_the_note_of_a_clock_ahead_is_put_right(kept):
    meetings = kept.own("meetings", "Meeting lines", late=True)
    kept.schedule(meetings, [NOON + 60, NOON + 7260])
    kept.now.t = NOON + 7260
    kept.mark_due("watch-meetings")
    kept.done(kept.take("watch-meetings"))
    kept.now.t = NOON + 60.4
    kept.mark_due("watch-meetings")              # it has come, and agentd has not taken it yet
    kept.now.t = NOON + 65
    kept.schedule(meetings, [NOON + 7260])
    firing = kept.take("watch-meetings")
    assert firing.times == (NOON + 60,)
    kept.done(firing)
    kept.schedule(meetings, [NOON + 7260])
    kept.now.t = NOON + 7260
    kept.mark_due("watch-meetings")
    assert kept.take("watch-meetings").times == (NOON + 7260,)


def test_when_it_last_spoke_is_left_alone_on_a_clock_that_is_right(kept):
    meetings = kept.own("meetings", "Meeting lines", late=True)
    kept.schedule(meetings, [NOON + 60])
    kept.now.t = NOON + 60.9
    kept.mark_due("watch-meetings")
    kept.done(kept.take("watch-meetings"))
    note = kept.folder("watch-meetings") / "last.json"
    before = note.read_bytes(), note.stat().st_mtime_ns
    for later in (60.9, 61, 6000):
        kept.now.t = NOON + later
        kept.schedule(meetings, [NOON + 9000])
        assert (note.read_bytes(), note.stat().st_mtime_ns) == before


def test_a_note_that_cannot_be_put_right_keeps_no_times_back(kept, monkeypatch, capsys):
    meetings = kept.own("meetings", "Meeting lines", late=True)
    kept.schedule(meetings, [NOON + 60])
    kept.now.t = NOON + 60
    kept.mark_due("watch-meetings")
    kept.done(kept.take("watch-meetings"))
    write = kept._write

    def full(path, *a, **kw):
        if path.name == "last.json":
            raise OSError(28, "No space left on device")
        write(path, *a, **kw)
    monkeypatch.setattr(kept, "_write", full)
    kept.now.t = NOON
    assert kept.schedule(meetings, [NOON + 60, NOON + 120]).times == (NOON + 60, NOON + 120)
    assert "No space left" in capsys.readouterr().err


def test_missed_times_are_let_go_unless_wanted(kept):
    for slug, late, want in (("a", False, ()), ("b", True, (NOON + 60,))):
        item = kept.own(slug, slug, late=late)
        kept.now.t = NOON
        kept.schedule(item, [NOON + 60])
        kept.now.t = NOON + 9000
        kept.mark_due(f"watch-{slug}")
        assert kept.take(f"watch-{slug}").times == want


def test_a_pause_of_an_own_watcher_holds_over_new_times_and_a_stop_is_a_pause(kept):
    meetings = kept.own("meetings", "Meeting lines")
    kept.schedule(meetings, [NOON + 60])
    assert kept.remove("watch-meetings").paused
    kept.schedule(meetings, [NOON + 120])
    assert kept.sd.enabled == set() and kept.get("watch-meetings").paused
    assert f"@{int(NOON) + 120}" in unit(kept, "watch-meetings", "timer")
    kept.resume("watch-meetings")
    assert kept.sd.enabled == {"bombadil-watch-meetings.timer"}


def test_times_systemd_did_not_take_are_given_to_it_again(kept):
    meetings = kept.own("meetings", "Meeting lines")
    kept.sd.refuse["enable"] = "Connection timed out"
    with pytest.raises(StandingError):
        kept.schedule(meetings, [NOON + 60])
    kept.sd.refuse.clear()
    kept = Standing(runner=kept.sd, clock_=kept.now)                # agentd was started again since
    assert kept.schedule(meetings, [NOON + 60]).times == (NOON + 60,)
    assert kept._run.enabled == {"bombadil-watch-meetings.timer"}
    calls = len(kept._run.calls)
    kept.schedule(meetings, [NOON + 60])
    assert len(kept._run.calls) == calls         # it has them now: nothing to do


def test_times_systemd_did_not_take_do_not_end_a_pause(kept):
    meetings = kept.own("meetings", "Meeting lines")
    kept.schedule(meetings, [NOON + 60])
    kept.pause("watch-meetings")
    kept.sd.refuse["daemon-reload"] = "Connection timed out"
    with pytest.raises(StandingError):
        kept.schedule(meetings, [NOON + 120])
    kept.sd.refuse.clear()
    kept.sd.calls.clear()
    assert kept.schedule(meetings, [NOON + 120]).paused
    assert kept.sd.verbs() == ["daemon-reload"] and kept.sd.enabled == set()


def test_a_watcher_of_the_persons_does_not_take_the_name_of_an_own_one(kept):
    meetings = kept.own("meetings", "Meeting lines")                # no calendar yet, so there is no unit of it
    theirs = kept.add("watch", "Meetings", "A new one.", check="exit 1").item
    assert theirs.name == "watch-meetings-2" and theirs.title == "Meetings"
    kept.schedule(meetings, [NOON + 60])
    assert [(i.name, i.own) for i in kept.items()] == [("watch-meetings-2", False), ("watch-meetings", True)]
    assert kept.add("promise", "Meetings", "Look.", at="+1h").item.name == "promise-meetings"


def test_an_own_watcher_with_no_times_stays_in_the_list(kept):
    meetings = kept.own("meetings", "Meeting lines")
    kept.schedule(meetings, [NOON + 60])
    kept.now.t = NOON + 5000
    kept.schedule(meetings, [])
    assert kept.get("watch-meetings").times == ()
    assert not (kept.units / "bombadil-watch-meetings.timer").exists()
    kept.schedule(meetings, [NOON + 6000])
    assert (kept.units / "bombadil-watch-meetings.timer").exists()


def test_many_times_keep_the_nearest(kept):
    item = kept.schedule(kept.own("meetings", "x"), [NOON + 60 * n for n in range(1, 200)])
    assert len(item.times) == standing.MAX_TIMES and item.times[0] == NOON + 60


@pytest.mark.parametrize("item, words", [
    (Item("promise", "x", "x", due=NOON), "tells you once, no AI"),
    (Item("promise", "x", "x", due=NOON, run="ls"), "tells you once and runs a command, no AI"),
    (Item("promise", "x", "x", every=60, checked=True, run="ls"),
     "looks every 1 min and tells you once and runs a command, no AI"),
    (Item("watch", "x", "x", every=600, path="/home/alex/Downloads/*.pdf", checked=True, run="ls"),
     "looks for *.pdf in Downloads and runs a command, no AI"),
    (Item("promise", "x", "x", every=60, checked=True), "looks every 1 min and tells you once, no AI"),
    (Item("watch", "x", "x", every=3600, checked=True), "looks every 1 h, no AI"),
    (Item("watch", "x", "x", every=600, path="/home/alex/Downloads", checked=True), "looks when Downloads changes, no AI"),
    (Item("watch", "x", "x", own=True, note="before each meeting, no AI"), "before each meeting, no AI"),
])
def test_how_it_looks_in_words(item, words):
    assert standing.how(item) == words


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck is not installed")
def test_the_checks_are_clean_shell(kept, tmp_path):
    f = tmp_path / "f"
    f.touch()
    for n, text in enumerate((CHECK.read_text(), standing.path_check(str(tmp_path)), standing.path_check(str(f)),
                              standing.path_check(f"{tmp_path}/*.p[d]f"))):
        script = tmp_path / f"s{n}.sh"
        script.write_text(text)
        r = subprocess.run(["shellcheck", str(script)], capture_output=True, text=True, check=False)
        assert r.returncode == 0, r.stdout
