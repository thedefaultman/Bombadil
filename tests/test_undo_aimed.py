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
