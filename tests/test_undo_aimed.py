"""Undo takes back the action it was offered for: going back to a restore point also takes everything that changed
after it, so a remote session's later asks, packages and settings are named first and "undo" is asked again."""

import json
import os
import time
from datetime import datetime

import pytest

from bombadil import changes, launcher, snapshots


class Points(snapshots.Snapshots):
    """snapper's list, kept in memory. `rolled` is what was rolled back to."""

    def __init__(self):
        self.points: list[snapshots.Snapshot] = []
        self.rolled: list[int] = []
        self.kept = ""

    @property
    def available(self):
        return True

    def create(self, description, **_):
        snap = snapshots.Snapshot(len(self.points) + 1, description, time.time())
        self.points.append(snap)
        return snap

    def list(self, limit=20):
        return list(self.points)

    def rollback(self, number):
        self.rolled.append(number)
        return True


@pytest.fixture(autouse=True)
def one_boot(monkeypatch):
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-1")
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT", raising=False)


@pytest.fixture
def machine(home):
    points = Points()
    return points, launcher.Launcher(snaps=points)


def turn(points, number, words):
    """A turn asked here: its restore point, taken now, and over at once."""
    point = points.create(f"turn:{number}: {words}")
    snapshots.note_end(point.number, time.time())
    return point


def remote(points, words):
    """What the hook of a remote session does before a prompt."""
    return points.create(snapshots.label_from_hook(json.dumps({"prompt": words})))


def undo(lx, point=0):
    return lx.run(launcher.Action("undo", point=point))


def install(home, name, at=None):
    stamp = datetime.fromtimestamp(at or time.time() + 5).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
    with (home / "pacman.log").open("a") as log:
        log.write(f"[{stamp}] [PACMAN] Running 'pacman -S {name}'\n[{stamp}] [ALPM] installed {name} (1.0-1)\n")


def setting(home, path, at=None):
    file = home / "etc" / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("x\n")
    at = at or time.time() + 5
    os.utime(file, (at, at))


def test_nothing_since_goes_back_at_once(machine):
    points, lx = machine
    turn(points, 1, "install htop")
    ok, text = undo(lx)
    assert ok and points.rolled == [1] and "“install htop”" in text and lx.confirm_point is None


def test_the_button_after_an_install_never_goes_back_to_a_remote_sessions_point(machine):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    remote(points, "what is the weather")
    ok, text = undo(lx, mine.number)
    assert not ok and points.rolled == [] and lx.confirm_point == mine.number
    assert "before “install htop” also takes back" in text and "“what is the weather”" in text
    ok, text = undo(lx, mine.number)     # the button on the warning, or "undo" again
    assert ok and points.rolled == [mine.number]
    assert "“install htop”" in text and "What a remote session was asked" in text
    ok, text = undo(lx)                  # one further back: the remote point went with it
    assert not ok and points.rolled == [mine.number] and "Nothing to undo yet." in text


def test_the_word_after_a_warning_means_the_same_as_the_button(machine):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    remote(points, "tidy up")
    assert undo(lx, mine.number)[0] is False
    ok, _ = undo(lx)
    assert ok and points.rolled == [mine.number]


def test_the_word_alone_says_that_the_newest_point_is_a_remote_sessions_before_it_goes_back(machine):
    points, lx = machine
    turn(points, 1, "install htop")
    asked = remote(points, "fix the printer")
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert "before a remote session was asked “fix the printer”, not before something you asked here" in text
    ok, _ = undo(lx)
    assert ok and points.rolled == [asked.number]     # that and no more: the install stays
    ok, _ = undo(lx)
    assert ok and points.rolled == [asked.number, 1]  # then the install


def test_a_remote_prompt_that_came_after_the_warning_is_said_too(machine):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    remote(points, "one")
    assert undo(lx, mine.number)[0] is False
    remote(points, "two")
    ok, text = undo(lx, mine.number)
    assert not ok and points.rolled == [] and "“two”" in text
    assert undo(lx, mine.number)[0] is True


def test_packages_and_settings_changed_since_are_named_before_they_are_lost(machine, home):
    points, lx = machine
    turn(points, 1, "install htop")
    install(home, "vim")
    setting(home, "NetworkManager/system-connections/home.nmconnection")
    setting(home, "resolv.conf")                  # the system rewrites these by itself
    setting(home, "cups/subscriptions.conf.O")
    setting(home, "pacman.d/gnupg/trustdb.gpg")
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert "the package vim that was installed, updated or removed since" in text
    assert "settings changed since (NetworkManager)" in text and "resolv.conf" not in text
    ok, text = undo(lx)
    assert ok and points.rolled == [1] and "go back too." in text


def test_a_fix_of_bombadils_own_put_in_since_is_named_before_it_is_lost(machine, home, monkeypatch):
    points, lx = machine
    monkeypatch.setenv("BOMBADIL_ROOT", str(home / "root"))
    turn(points, 1, "install htop")

    def fix(name, title, status, made):
        folder = home / "root/var/lib/bombadil/fixes" / name
        folder.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps(
            {"id": name, "title": title, "status": status,
             "made": datetime.fromtimestamp(made).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")}))

    fix("older", "An older fix", "kept", time.time() - 900)       # in before the point: going back keeps it
    fix("gone", "Taken out again", "reverted", time.time() + 30)
    fix("mail", "Mail signs in again", "kept", time.time() + 30)
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert "also takes back Bombadil's own fix “Mail signs in again”. Say undo again" in text
    assert "older" not in text and "Taken out" not in text
    ok, text = undo(lx)
    assert ok and points.rolled == [1] and "goes back too." in text


def test_a_fix_taken_out_since_is_named_because_going_back_puts_it_in_again(machine, home, monkeypatch):
    points, lx = machine
    monkeypatch.setenv("BOMBADIL_ROOT", str(home / "root"))
    point = turn(points, 1, "install htop")

    def fix(name, title, status, made, ended):
        def said(t):
            return datetime.fromtimestamp(t).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
        folder = home / "root/var/lib/bombadil/fixes" / name
        folder.mkdir(parents=True)
        (folder / "meta.json").write_text(json.dumps(
            {"id": name, "title": title, "status": status, "made": said(made), "ended": said(ended)}))

    fix("out", "Mail signs in again", "reverted", point.at - 900, time.time() + 30)
    fix("aside", "The clock keeps time", "aside", point.at - 900, time.time() + 40)
    fix("before", "Gone already", "reverted", point.at - 900, point.at - 600)     # out before the point
    fix("after", "Came and went", "reverted", point.at + 30, time.time() + 40)    # not in at the point
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert ("also takes back the removal of Bombadil's own fixes “Mail signs in again” and “The clock keeps time”. "
            "Say undo again") in text
    assert "Gone already" not in text and "Came and went" not in text
    ok, text = undo(lx)
    assert ok and points.rolled == [point.number] and "goes back too." in text


def test_going_back_to_a_point_no_turn_made_names_a_fix_put_in_since(machine, home, monkeypatch):
    points, lx = machine
    monkeypatch.setenv("BOMBADIL_ROOT", str(home / "root"))
    point = points.create("turn: by hand")             # `bombadil snapshot`: no turn, so no end is noted
    folder = home / "root/var/lib/bombadil/fixes/mail"
    folder.mkdir(parents=True)
    made = datetime.fromtimestamp(time.time() + 30).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
    (folder / "meta.json").write_text(json.dumps({"id": "mail", "title": "t" * 80, "status": "kept", "made": made}))
    ok, text = lx.go_back(point.number)
    assert not ok and points.rolled == []
    assert f"Bombadil's own fix “{'t' * 59}…”" in text


def test_what_changed_before_the_turn_was_over_is_the_turns(machine, home):
    points, lx = machine
    before = time.time() - 60
    install(home, "htop", at=before)
    setting(home, "htoprc", at=before)
    turn(points, 1, "install htop")
    ok, _ = undo(lx)
    assert ok and points.rolled == [1]


def test_a_turn_asked_here_since_goes_first(machine):
    points, lx = machine
    old = turn(points, 1, "install htop")
    turn(points, 2, "set the wallpaper")
    ok, text = undo(lx, old.number)
    assert not ok and points.rolled == [] and text.startswith("“set the wallpaper” ran after that")
    assert lx.confirm_point is None


def test_a_press_takes_back_its_own_turn_once_and_never_one_further(machine):
    points, lx = machine
    turn(points, 1, "install htop")
    mine = turn(points, 2, "install vim")
    assert undo(lx, mine.number)[0] is True
    ok, text = undo(lx, mine.number)
    assert not ok and text == "That is undone already, once you restart." and points.rolled == [mine.number]


def test_a_press_on_a_turn_that_ran_after_an_undo_puts_back_its_files_as_the_word_does(machine):
    points, lx = machine
    turn(points, 1, "install htop")
    assert undo(lx)[0] is True
    later = turn(points, 2, "install vim")
    ok, text = undo(lx, later.number)
    assert ok and "Already undone" in text and points.rolled == [1]


def test_a_point_that_snapper_pruned_is_not_replaced_by_another(machine):
    points, lx = machine
    turn(points, 1, "install htop")
    ok, text = undo(lx, 99)
    assert not ok and points.rolled == [] and "gone" in text


def test_the_agents_undo_is_warned_and_the_turn_that_heard_it_is_not_what_is_undone(machine, monkeypatch):
    points, lx = machine
    turn(points, 1, "install htop")
    asked = remote(points, "tidy up")
    asking = turn(points, 2, "undo that")                      # the turn in which the agent calls rollback
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", str(asking.number))
    ok, text = undo(lx)
    # "Undo that" is about the last thing before this turn, which is a remote session's: it says so first.
    assert not ok and "“tidy up”" in text and points.rolled == []
    yes = turn(points, 3, "yes")
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", str(yes.number))
    ok, _ = undo(lx)
    assert ok and points.rolled == [asked.number]              # not the turn that only heard the warning


def test_a_warning_holds_for_this_boot_and_a_while(machine, monkeypatch):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    remote(points, "tidy up")
    assert undo(lx, mine.number)[0] is False
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    assert undo(lx, mine.number)[0] is False               # warned again
    later = time.time() + launcher.ASK_STAYS + 1
    monkeypatch.setattr(launcher.time, "time", lambda: later)
    assert undo(lx, mine.number)[0] is False
    assert points.rolled == []


def test_going_back_to_a_number_says_what_has_run_since(machine):
    points, lx = machine
    update = turn(points, 1, "update")
    turn(points, 2, "install vim")
    remote(points, "tidy up")
    ok, text = lx.go_back(update.number, "Update")
    assert not ok and points.rolled == [] and lx.confirm_point == update.number
    assert "“install vim”" in text and "“tidy up”" in text and "Ask again" in text
    ok, _ = lx.go_back(update.number, "Update")
    assert ok and points.rolled == [update.number]


def test_the_card_never_offers_a_remote_sessions_point_as_a_turn_here(machine):
    points, lx = machine
    turn(points, 1, "install htop")
    remote(points, "tidy up")
    assert lx.undoes() == 1 and lx.undo_target().number == 1


def test_an_end_is_forgotten_with_its_stretch(home):
    snapshots.note_end(4, 100.0)
    assert snapshots.ended(4) == 100.0 and snapshots.ended(5) is None
    snapshots.forget_stretch(4)
    assert snapshots.ended(4) is None


def test_a_new_points_notes_outlast_older_ones_with_higher_numbers(home):
    """A refresh starts snapper's numbers again while the home folder keeps the notes, so the oldest written make room,
    never the lowest number."""
    high = range(200, 200 + snapshots.STRETCHES_KEPT)
    for number in high:
        snapshots.note_stretch(number, [number, number + 1])
        snapshots.note_end(number, 100.0)
        snapshots.note_turn(number, number, "u.scope", "old")
        snapshots.note_warned(number)
    snapshots.note_stretch(2, [7, 8])
    snapshots.note_end(2, 200.0)
    snapshots.note_turn(2, 7, "n.scope", "new")
    snapshots.note_warned(2)
    assert snapshots.stretch_of(2) == [7, 8] and snapshots.ended(2) == 200.0
    assert snapshots.units_on(2) == {"n.scope"} and 2 in snapshots.warned()
    first = high[0]
    assert snapshots.stretch_of(first) == [] and snapshots.ended(first) is None
    assert snapshots.turns_on(first) == [] and first not in snapshots.warned()


def test_changes_read_nothing_where_there_is_nothing_to_read(home):
    assert changes.packages(0) == [] and changes.settings(0) == []
    install(home, "a", at=time.time() - 100)
    install(home, "b")
    install(home, "b")
    assert changes.packages(time.time() - 10) == ["b"]


def timed(points, number, words, start, end):
    """A turn whose restore point was taken `start` seconds from a while ago, and which was over at `end`."""
    point = points.create(f"turn:{number}: {words}")
    point.at = BASE + start
    snapshots.note_end(point.number, BASE + end)
    return point


BASE = time.time() - 3600


@pytest.mark.parametrize("applied", [False, True], ids=["before the restart", "after it"])
def test_a_second_undo_names_what_changed_between_the_turns(machine, home, monkeypatch, applied):
    points, lx = machine
    timed(points, 1, "install htop", 0, 10)
    install(home, "vim", BASE + 100)                  # by hand, between the two turns
    second = timed(points, 2, "install git", 200, 300)
    install(home, "git", BASE + 250)                  # the second turn's own
    ok, text = undo(lx)
    assert ok and points.rolled == [second.number] and "vim" not in text
    if applied:
        monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    ok, text = undo(lx)
    assert not ok and points.rolled == [second.number]
    assert "the package vim" in text and "git" not in text.split("also takes back")[1]


def test_a_point_marked_as_empty_leaves_nothing_out(machine, home):
    points, lx = machine
    timed(points, 1, "install htop", 0, 10)
    install(home, "vim", BASE + 100)
    empty = timed(points, 2, "stopped by the limit", 200, 201)
    lx.skip_restore_point(empty.number, None)          # undone as far as "undo" goes, though nothing went back
    ok, text = undo(lx)
    assert not ok and points.rolled == [] and "the package vim" in text


def warned_in_a_turn(points, lx, monkeypatch, changed=False):
    """A remote prompt, then a turn in which the agent asked for an undo and was warned."""
    remote(points, "tidy up")
    asking = turn(points, 2, "undo that")
    monkeypatch.setenv("BOMBADIL_TURN_SNAPSHOT", str(asking.number))
    assert undo(lx)[0] is False and points.rolled == []
    monkeypatch.delenv("BOMBADIL_TURN_SNAPSHOT")
    lx.turn_over(asking.number, changed)
    return asking


@pytest.mark.parametrize("later", ["much later", "after a restart"])
def test_a_turn_that_only_heard_the_warning_is_never_what_undo_is_about(machine, monkeypatch, later):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    asking = warned_in_a_turn(points, lx, monkeypatch)
    if later == "much later":
        then = time.time() + launcher.ASK_STAYS + 1
        monkeypatch.setattr(launcher.time, "time", lambda: then)
    else:
        monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")
    assert lx.undo_target().number == mine.number
    ok, text = undo(lx)
    assert not ok and points.rolled == [] and "“tidy up”" in text and "undo that" not in text
    assert undo(lx)[0] is True and asking.number not in points.rolled


def test_a_turn_that_was_warned_and_did_something_else_is_a_turn_like_any_other(machine, monkeypatch):
    points, lx = machine
    turn(points, 1, "install htop")
    asking = warned_in_a_turn(points, lx, monkeypatch, changed=True)
    assert asking.number not in snapshots.warned() and lx.undo_target().number == asking.number
    ok, _ = undo(lx)
    assert ok and points.rolled == [asking.number]


def test_what_an_agent_was_told_is_said_to_the_person_too(machine, monkeypatch):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    warned_in_a_turn(points, lx, monkeypatch)
    ok, text = undo(lx, mine.number)
    assert not ok and points.rolled == [] and "“tidy up”" in text
    assert undo(lx, mine.number)[0] is True


def test_asking_first_changes_nothing(machine):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    assert lx.undo_would_ask(launcher.Action("undo")) is None and points.rolled == []
    remote(points, "tidy up")
    said = lx.undo_would_ask(launcher.Action("undo", point=mine.number))
    assert "“tidy up”" in said and points.rolled == [] and lx.confirm_point == mine.number
    assert lx.undo_would_ask(launcher.Action("undo", point=mine.number)) is None and points.rolled == []
    assert undo(lx, mine.number)[0] is True


def test_go_back_names_a_later_turn_with_the_same_words(machine):
    points, lx = machine
    turn(points, 1, "continue")
    turn(points, 2, "continue")
    assert "what ran since (“continue”)" in lx.go_back_would_ask(1, "continue", "Ask again.")
    assert lx.go_back(1)[0] is True and points.rolled == [1]


def test_go_back_says_how_to_confirm_as_its_caller_asks(machine):
    points, lx = machine
    turn(points, 1, "Update")
    turn(points, 2, "install git")
    ok, text = lx.go_back(1, "Update", "Press Restart and go back again. The computer restarts then.")
    assert not ok and text.endswith("Press Restart and go back again. The computer restarts then.")


@pytest.mark.parametrize("since,says", [("a setting", "Settings changed since (fstab) go back too."),
                                        ("a remote ask", "What a remote session was asked (“one”) goes back too.")])
def test_what_goes_too_is_said_with_the_right_verb(machine, home, since, says):
    points, lx = machine
    mine = turn(points, 1, "install htop")
    if since == "a setting":
        setting(home, "fstab")
    else:
        remote(points, "one")
    assert undo(lx, mine.number)[0] is False
    ok, text = undo(lx, mine.number)
    assert ok and says in text


@pytest.mark.parametrize("lines, only", [
    (["[ALPM] installed ffmpeg (7.1-1)"], True),
    (["[ALPM] installed libass (0.17-1)", "[ALPM] installed ffmpeg (7.1-1)"], True),   # what it needs came with it
    (["[ALPM] reinstalled ffmpeg (7.1-1)"], True),
    (["[ALPM] upgraded ffmpeg (7.0-1 -> 7.1-1)"], True),                              # itself: asked for by name
    (["[ALPM] removed ffmpeg-git (1-1)", "[ALPM] installed ffmpeg (7.1-1)"], True),    # swapped, nothing updated
    (["[ALPM] upgraded openssl (3.4.0-1 -> 3.4.1-1)", "[ALPM] installed ffmpeg (7.1-1)"], False),
    ([], False),                                             # it failed, or had nothing to do: no install is claimed
    (["[ALPM] removed ffmpeg-git (1-1)"], False),
])
def test_pacman_only_added_when_its_log_shows_an_install_and_no_other_update(home, lines, only):
    at = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime())
    run = ["[PACMAN] Running 'pacman -Syu ffmpeg'", *lines]
    (home / "pacman.log").write_text("".join(f"[{at}] {line}\n" for line in run))
    assert changes.only_added(time.time() - 2, {"ffmpeg"}) is only
    assert changes.only_added(time.time() + 60, {"ffmpeg"}) is False    # nothing since then: it cannot say


def test_without_pacmans_log_nothing_is_said_of_what_it_did(home):
    assert changes.only_added(0, {"ffmpeg"}) is False


@pytest.mark.parametrize("change", [
    lambda etc: (etc / "conf.d" / "new.conf").write_text("x"),
    lambda etc: (etc / "conf.d" / "kept.conf").write_text("changed"),
    lambda etc: (etc / "conf.d" / "kept.conf").unlink(),
    lambda etc: (etc / "conf.d" / "kept.conf").rename(etc / "conf.d" / "kept.conf.off"),
    lambda etc: (etc / "conf.d" / "kept.conf").chmod(0o600),
    lambda etc: (etc / "wants" / "sshd.service").unlink(),                             # a service turned off
    lambda etc: (etc / "conf.d").chmod(0o700),
])
def test_the_fingerprint_of_etc_sees_what_a_rollback_would_put_back(home, change):
    etc = home / "etc"
    (etc / "conf.d").mkdir(parents=True)
    (etc / "wants").mkdir()
    (etc / "conf.d" / "kept.conf").write_text("x")
    (etc / "wants" / "sshd.service").symlink_to("/usr/lib/systemd/system/sshd.service")
    before = changes.fingerprint()
    assert changes.fingerprint() == before
    (etc / "resolv.conf").write_text("nameserver 1.1.1.1")                              # rewritten by itself
    assert changes.fingerprint() == before
    change(etc)
    assert changes.fingerprint() != before


def test_a_folder_of_etc_that_cannot_be_listed_still_shows_what_came_into_it(home, monkeypatch):
    etc = home / "etc"
    (etc / "sudoers.d").mkdir(parents=True)
    real = os.scandir

    def closed(path):
        if str(path).endswith("sudoers.d"):
            raise PermissionError(path)
        return real(path)
    monkeypatch.setattr(changes.os, "scandir", closed)
    before = changes.fingerprint()
    os.utime(etc / "sudoers.d", ns=(1, 1))          # what adding a file there does to the folder's own time
    assert changes.fingerprint() != before


# -- what goes back that was not the task's own, and a task with no noted end --------------------------------


def transaction(home, name, unit, at=None):
    """A line as bombadil-note-transaction writes it: who asked pacman for `name`."""
    with (home / "transactions.log").open("a") as log:
        log.write(f"{int(at or time.time())} {unit} {name}\n")


def running(points, words, unit="bombadil-turn-1-1-1", number=1):
    """A turn that began: its restore point and the scope it is noted under, with no end yet."""
    point = points.create(f"turn:{number}: {words}")
    snapshots.note_turn(point.number, number, unit, words)
    return point


def test_a_turn_with_no_noted_end_is_asked_for_twice_and_says_what_changed_since_it_began(machine, home):
    points, lx = machine
    point = points.create("turn:1: install htop")     # cut off by a power-off, or from before ends were noted
    install(home, "htop")
    setting(home, "htoprc")
    ok, text = undo(lx)
    assert not ok and points.rolled == [] and lx.confirm_point == point.number
    assert text == ("“install htop” has no record of when it ended, so going back takes everything changed since it "
                    "began, which includes the package htop that was installed, updated or removed since and settings "
                    "changed since (htoprc). Say undo again to do it.")
    ok, _ = undo(lx)
    assert ok and points.rolled == [point.number]


def test_a_turn_with_no_noted_end_is_asked_for_twice_even_when_nothing_is_seen_to_have_changed(machine):
    points, lx = machine
    points.create("turn:1: tidy the downloads")
    ok, text = undo(lx)
    assert not ok and points.rolled == [] and "everything changed since it began." in text
    assert undo(lx)[0] is True


def test_the_turn_that_runs_now_is_not_one_whose_end_was_lost(machine):
    points, lx = machine
    point = running(points, "install htop")
    assert lx.undo_would_ask(launcher.Action("undo"), running=point.number) is None
    assert "no record of when it ended" in lx.undo_would_ask(launcher.Action("undo"))


def test_what_somebody_else_installed_while_it_ran_is_named_and_its_own_is_not(machine, home):
    points, lx = machine
    point = running(points, "set up the printer")
    transaction(home, "cups-filters", "bombadil-turn-1-1-1.scope")     # the task's own
    transaction(home, "vim", "session-3.scope")                        # a terminal
    transaction(home, "htop", "bombadil-remote-claude-7-9.scope")      # a remote session
    snapshots.note_end(point.number, time.time() + 1)
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert "also takes back the packages vim and htop that were installed" in text and "cups-filters" not in text
    assert undo(lx)[0] is True


def test_what_somebody_else_installed_while_it_still_runs_is_said_before_anything_stops(machine, home):
    points, lx = machine
    point = running(points, "set up the scanner")
    transaction(home, "nano", "session-3.scope")
    said = lx.undo_would_ask(launcher.Action("undo"), running=point.number)
    assert said and "the package nano" in said and lx.confirm_point == point.number


def test_nothing_is_told_apart_where_a_turns_scope_is_not_known(machine, home):
    points, lx = machine
    point = running(points, "set up the printer", unit=None)
    transaction(home, "cups-filters", "-")
    snapshots.note_end(point.number, time.time() + 1)
    assert undo(lx)[0] is True


def test_a_remote_session_that_was_working_while_it_ran_is_named(machine):
    points, lx = machine
    point = turn(points, 1, "install htop")
    snapshots.note_remote_busy(point.number)
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert "also takes back whatever a remote session changed while it ran." in text
    ok, text = undo(lx)
    assert ok and "Whatever a remote session changed while it ran goes back too." in text


def test_tasks_that_ran_together_are_named_before_they_are_taken_back(machine):
    points, lx = machine
    point = turn(points, 1, "rename my photos")
    snapshots.note_stretch(point.number, [1, 2])
    snapshots.note_turn(point.number, 1, "a", "rename my photos")
    snapshots.note_turn(point.number, 2, "b", "why is my printer not showing up?")
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert ("Going back to before “rename my photos” also takes back what “why is my printer not showing up?” did "
            "at the same time.") in text
    ok, text = undo(lx)
    assert ok and points.rolled == [point.number]
    assert "did at the same time goes back too." in text and "ran on the same restore point" not in text


def test_tasks_that_agentd_already_warned_of_are_not_said_twice(machine):
    points, lx = machine
    point = turn(points, 1, "rename my photos")
    snapshots.note_stretch(point.number, [1, 2])
    lx.told_beside(point.number)
    ok, text = undo(lx)
    assert ok and "The task that ran with it went back too." in text


def test_what_was_put_in_usr_local_and_opt_and_flatpak_apps_since_are_named(machine, home):
    points, lx = machine
    turn(points, 1, "install htop")
    later = time.time() + 5
    for path in ("usr/local/bin/mytool", "opt/thing/run", "usr/local/share/old"):
        file = home / "root" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x")
        stamp = later if "old" not in path else time.time() - 3600
        os.utime(file, (stamp, stamp))
    app = home / "root/var/lib/flatpak/app/org.example.App/x86_64/stable"
    app.mkdir(parents=True)
    (app / "active").symlink_to("abc123")
    os.utime(app / "active", (later, later), follow_symlinks=False)
    ok, text = undo(lx)
    assert not ok and points.rolled == []
    assert "what was put in /usr/local and /opt since" in text and "the Flatpak app org.example.App" in text


def test_what_was_unpacked_or_moved_there_counts_though_it_is_old(home, monkeypatch):
    monkeypatch.setattr(changes, "ROOT", home / "root")
    since = time.time() - 5
    file = home / "root/opt/thing/run"
    file.parent.mkdir(parents=True)
    file.write_text("x")
    os.utime(file, (since - 3600, since - 3600))      # unpacked from an archive made an hour ago
    os.utime(file.parent, (since - 3600, since - 3600))
    assert changes.folders(since) == ["/opt"]
    assert changes.folders(time.time() + 5) == []


def test_going_back_an_update_that_was_cut_off_is_asked_for_twice(machine):
    points, lx = machine
    point = points.create("turn:1: Update")
    ok, text = lx.go_back(point.number, "Update", "Press it again.")
    assert not ok and points.rolled == []
    assert text == ("“Update” has no record of when it ended, so going back takes everything changed since it "
                    "began. Press it again.")
    assert lx.go_back(point.number, "Update", "Press it again.")[0] is True
    assert points.rolled == [point.number]


def test_outside_reads_only_the_times_of_the_task(home):
    transaction(home, "before", "session-1.scope", at=100)
    transaction(home, "during", "session-1.scope", at=205)
    transaction(home, "own", "bombadil-turn-1-1-1.scope", at=205)
    transaction(home, "after", "session-1.scope", at=900)
    (home / "transactions.log").open("a").write("not a line\n")
    assert changes.outside(200, 300, {"bombadil-turn-1-1-1"}) == ["during"]
    assert changes.outside(200, 300, {"bombadil-turn-1-1-1"}, taken=(204, 206)) == []


def test_the_turns_of_a_point_are_forgotten_with_it(home):
    snapshots.note_turn(4, 1, "a", "one")
    snapshots.note_turn(4, 2, "b", "two")
    snapshots.note_remote_busy(4)
    assert snapshots.units_on(4) == {"a", "b"} and snapshots.remote_busy(4)
    snapshots.reopen(4)                       # what goes with an update runs on the same point
    assert snapshots.units_on(4) == {"a", "b"}
    snapshots.forget_stretch(4)               # snapper gave the number to another point
    assert snapshots.turns_on(4) == [] and snapshots.units_on(4) is None and not snapshots.remote_busy(4)
