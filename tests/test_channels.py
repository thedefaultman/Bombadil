"""scripts/release/channels.py: which build goes to stable, and what a channel remembers (docs/architecture/releases.md)."""
import importlib.util
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "release" / "channels.py"
spec = importlib.util.spec_from_file_location("channels", SCRIPT)
channels = importlib.util.module_from_spec(spec)
spec.loader.exec_module(channels)

NOW = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)


def build(ident, commit="a" * 40, age_days=0.0, **extra):
    version, _, release = ident.rpartition("-")
    return {
        "id": ident,
        "commit": commit,
        "built_at": (NOW - timedelta(days=age_days)).strftime(channels.TIME),
        "package": f"bombadil-{ident}-any.pkg.tar.zst",
        "keyring": "bombadil-keyring-20261201-1-any.pkg.tar.zst",
        **extra,
    }


def git(repo, *args):
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": "/usr/bin:/bin", "HOME": str(repo)}
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


def commit(repo, name, message=None):
    (repo / name).write_text(name)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message or f"Add {name}")
    return git(repo, "rev-parse", "HEAD")


def test_builds_are_ordered_by_version_and_then_by_release_number_as_a_number():
    assert channels.order("2026.12.25-99") < channels.order("2026.12.25-100")
    assert channels.order("2026.12.24-500") < channels.order("2026.12.25-3")
    with pytest.raises(ValueError):
        channels.order("2026.12.25")


def test_recording_a_build_puts_it_first_and_a_second_record_of_the_same_build_replaces_it():
    data = channels.record({"builds": []}, "testing", build("2026.12.24-10"))
    data = channels.record(data, "testing", build("2026.12.25-11"))
    assert [b["id"] for b in data["builds"]] == ["2026.12.25-11", "2026.12.24-10"]
    data = channels.record(data, "testing", build("2026.12.25-11", commit="b" * 40))
    assert [b["id"] for b in data["builds"]] == ["2026.12.25-11", "2026.12.24-10"]
    assert data["builds"][0]["commit"] == "b" * 40
    assert data["channel"] == "testing"


def test_a_builds_files_are_its_packages_and_the_databases_under_its_own_name_each_with_a_signature():
    names = channels.files_of(build("2026.12.25-11"))
    assert names == [
        "bombadil-2026.12.25-11-any.pkg.tar.zst", "bombadil-2026.12.25-11-any.pkg.tar.zst.sig",
        "bombadil-keyring-20261201-1-any.pkg.tar.zst", "bombadil-keyring-20261201-1-any.pkg.tar.zst.sig",
        "repo-2026.12.25-11.db.tar.zst", "repo-2026.12.25-11.db.tar.zst.sig",
        "repo-2026.12.25-11.files.tar.zst", "repo-2026.12.25-11.files.tar.zst.sig",
    ]


def test_pruning_keeps_the_newest_builds_and_names_only_files_no_kept_build_uses():
    data = {"builds": [build("2026.12.25-12"), build("2026.12.25-11"), build("2026.12.24-10")]}
    kept, gone = channels.prune(data, 2)
    assert [b["id"] for b in kept["builds"]] == ["2026.12.25-12", "2026.12.25-11"]
    assert "bombadil-2026.12.24-10-any.pkg.tar.zst" in gone
    assert "repo-2026.12.24-10.db.tar.zst.sig" in gone
    # The keyring is shared by every build, and the kept ones still use it.
    assert not [n for n in gone if "keyring" in n]


def test_pruning_with_room_to_spare_deletes_nothing():
    kept, gone = channels.prune({"builds": [build("2026.12.25-11")]}, 5)
    assert gone == [] and len(kept["builds"]) == 1


def test_a_build_is_refused_when_a_later_one_is_already_published_but_a_repeat_of_the_same_one_is_fine(tmp_path):
    f = tmp_path / "builds.json"
    f.write_text(json.dumps({"channel": "testing", "builds": [build("2026.12.25-12")]}))
    assert subprocess.run([str(SCRIPT), "newer", str(f), "2026.12.25-11"], capture_output=True).returncode == 1
    assert subprocess.run([str(SCRIPT), "newer", str(f), "2026.12.25-12"], capture_output=True).returncode == 0
    assert subprocess.run([str(SCRIPT), "newer", str(f), "2026.12.25-13"], capture_output=True).returncode == 0
    # A channel with nothing in it (no file at all) takes any build.
    assert subprocess.run([str(SCRIPT), "newer", str(tmp_path / "none.json"), "2026.12.25-1"], capture_output=True).returncode == 0


def test_the_record_command_writes_the_file_and_rejects_a_short_commit(tmp_path):
    f = tmp_path / "builds.json"
    args = [str(SCRIPT), "record", str(f), "--channel", "testing", "--id", "2026.12.25-11", "--built-at",
            "2026-12-25T05:31:00Z", "--package", "bombadil-2026.12.25-11-any.pkg.tar.zst", "--keyring",
            "bombadil-keyring-20261201-1-any.pkg.tar.zst"]
    assert subprocess.run([*args, "--commit", "abc123"], capture_output=True).returncode != 0
    assert not f.exists()
    assert subprocess.run([*args, "--commit", "c" * 40], capture_output=True).returncode == 0
    assert json.loads(f.read_text())["builds"][0]["commit"] == "c" * 40


def say_into(lines):
    return lines.append


def test_the_first_build_in_stable_is_the_owners_call_and_a_schedule_never_makes_it(repo):
    c1 = commit(repo, "a")
    testing = {"builds": [build("2026.12.20-1", commit=c1, age_days=30)]}
    said = []
    assert channels.choose(testing, {"builds": []}, NOW, str(repo), "main", say=say_into(said)) is None
    assert "owner's call" in said[0]
    # The owner names a build, or asks for the newest, and then it goes.
    assert channels.choose(testing, {"builds": []}, NOW, str(repo), "main", wanted="2026.12.20-1") == "2026.12.20-1"
    assert channels.choose(testing, {"builds": []}, NOW, str(repo), "main", newest=True) == "2026.12.20-1"
    assert channels.choose(testing, {"builds": []}, NOW, str(repo), "main", wanted="2026.1.1-1") is None


def test_a_build_goes_to_stable_after_three_days_and_a_younger_one_waits(repo):
    c1, c2, c3 = commit(repo, "a"), commit(repo, "b"), commit(repo, "c")
    stable = {"builds": [build("2026.12.10-1", commit=c1, age_days=14)]}
    testing = {"builds": [build("2026.12.25-3", commit=c3, age_days=1), build("2026.12.20-2", commit=c2, age_days=5),
                          stable["builds"][0]]}
    said = []
    assert channels.choose(testing, stable, NOW, str(repo), "main", say=say_into(said)) == "2026.12.20-2"
    assert any("under 3 days" in line for line in said)
    # With only the young one, nothing goes.
    young = {"builds": [testing["builds"][0], stable["builds"][0]]}
    assert channels.choose(young, stable, NOW, str(repo), "main") is None


def test_the_soak_is_exactly_three_days():
    assert channels.SOAK_DAYS == 3


def test_a_revert_of_a_commit_the_build_carries_holds_it_back_and_an_older_build_without_it_goes(repo):
    c1 = commit(repo, "a")
    c2 = commit(repo, "b")
    c3 = commit(repo, "c")
    git(repo, "revert", "--no-edit", c3)  # on main, after both candidates
    stable = {"builds": [build("2026.12.10-1", commit=c1, age_days=14)]}
    testing = {"builds": [build("2026.12.22-3", commit=c3, age_days=4), build("2026.12.21-2", commit=c2, age_days=5)]}
    said = []
    assert channels.choose(testing, stable, NOW, str(repo), "main", say=say_into(said)) == "2026.12.21-2"
    assert any("reverted" in line for line in said)


def test_a_revert_that_is_already_in_the_build_does_not_hold_it_back(repo):
    c1 = commit(repo, "a")
    c2 = commit(repo, "b")
    git(repo, "revert", "--no-edit", c2)
    c3 = git(repo, "rev-parse", "HEAD")
    stable = {"builds": [build("2026.12.10-1", commit=c1, age_days=14)]}
    testing = {"builds": [build("2026.12.22-3", commit=c3, age_days=4)]}
    assert channels.choose(testing, stable, NOW, str(repo), "main") == "2026.12.22-3"


def test_a_revert_of_something_older_than_stable_does_not_hold_anything_back(repo):
    c0 = commit(repo, "z")
    c1 = commit(repo, "a")
    c2 = commit(repo, "b")
    git(repo, "revert", "--no-edit", c0)
    stable = {"builds": [build("2026.12.10-1", commit=c1, age_days=14)]}
    testing = {"builds": [build("2026.12.21-2", commit=c2, age_days=5)]}
    assert channels.choose(testing, stable, NOW, str(repo), "main") == "2026.12.21-2"


def test_a_revert_that_names_a_short_hash_is_found(repo):
    c1 = commit(repo, "a")
    c2 = commit(repo, "b")
    commit(repo, "c", message=f"Take it back\n\nThis reverts commit {c2[:10]}.")
    stable = {"builds": [build("2026.12.10-1", commit=c1, age_days=14)]}
    testing = {"builds": [build("2026.12.21-2", commit=c2, age_days=5)]}
    assert channels.choose(testing, stable, NOW, str(repo), "main") is None


def test_nothing_goes_when_stable_is_already_the_newest_and_the_owner_cannot_go_backwards(repo):
    c1 = commit(repo, "a")
    stable = {"builds": [build("2026.12.20-5", commit=c1, age_days=6)]}
    testing = {"builds": [build("2026.12.20-5", commit=c1, age_days=6), build("2026.12.19-4", commit=c1, age_days=7)]}
    assert channels.choose(testing, stable, NOW, str(repo), "main") is None
    assert channels.choose(testing, stable, NOW, str(repo), "main", wanted="2026.12.19-4") is None
    assert channels.choose(testing, stable, NOW, str(repo), "main", newest=True) is None


def test_choose_prints_the_id_and_the_reason_goes_to_the_other_stream(repo, tmp_path):
    c1, c2 = commit(repo, "a"), commit(repo, "b")
    (tmp_path / "t.json").write_text(json.dumps({"builds": [build("2026.12.21-2", commit=c2, age_days=5)]}))
    (tmp_path / "s.json").write_text(json.dumps({"builds": [build("2026.12.10-1", commit=c1, age_days=14)]}))
    r = subprocess.run([str(SCRIPT), "choose", "--testing", str(tmp_path / "t.json"), "--stable", str(tmp_path / "s.json"),
                        "--git-dir", str(repo), "--branch", "main", "--now", "2026-12-25T12:00:00Z"], capture_output=True, text=True)
    assert r.returncode == 0
    assert r.stdout.strip() == "2026.12.21-2"
    assert "3 days" in r.stderr or "testing for" in r.stderr


def aged(ident, age_days):
    return build(ident, age_days=age_days)


def test_pruning_keeps_the_newest_build_that_is_old_enough_to_promote_besides_the_newest_ones():
    data = {"builds": [aged("2026.12.25-5", 0.1), aged("2026.12.25-4", 0.5), aged("2026.12.25-3", 1.0),
                       aged("2026.12.25-2", 2.0), aged("2026.12.25-1", 4.0), aged("2026.12.24-9", 6.0)]}
    kept, gone = channels.prune(data, 2, NOW, 3)
    assert [b["id"] for b in kept["builds"]] == ["2026.12.25-5", "2026.12.25-4", "2026.12.25-1"]
    assert "bombadil-2026.12.25-1-any.pkg.tar.zst" not in gone and "bombadil-2026.12.24-9-any.pkg.tar.zst" in gone
    assert "bombadil-2026.12.25-3-any.pkg.tar.zst" in gone
    # and the rule can then pick it
    stable = {"builds": [aged("2026.12.24-9", 6.0)]}
    assert channels.order("2026.12.25-1") > channels.order("2026.12.24-9")
    assert kept["builds"][-1]["id"] == "2026.12.25-1" and (NOW - channels.parse_time(kept["builds"][-1]["built_at"])).days >= 3
    assert stable["builds"]


def test_pruning_keeps_nothing_extra_when_a_kept_build_is_already_old_enough_or_none_is():
    old = {"builds": [aged("2026.12.25-3", 5.0), aged("2026.12.25-2", 6.0), aged("2026.12.25-1", 7.0)]}
    assert [b["id"] for b in channels.prune(old, 2, NOW, 3)[0]["builds"]] == ["2026.12.25-3", "2026.12.25-2"]
    young = {"builds": [aged("2026.12.25-3", 0.1), aged("2026.12.25-2", 0.2), aged("2026.12.25-1", 0.3)]}
    assert [b["id"] for b in channels.prune(young, 2, NOW, 3)[0]["builds"]] == ["2026.12.25-3", "2026.12.25-2"]
    # without a clock it is the count and nothing else
    assert [b["id"] for b in channels.prune(old, 1)[0]["builds"]] == ["2026.12.25-3"]


def run_cli(*args):
    return subprocess.run(["python3", str(SCRIPT), *args], capture_output=True, text=True)


def test_a_file_that_cannot_be_read_is_status_2_and_a_later_build_is_status_1(tmp_path):
    f = tmp_path / "builds.json"
    f.write_text(json.dumps({"builds": [build("2026.12.25-132")]}))
    assert run_cli("newer", str(f), "2026.12.25-131").returncode == 1
    assert run_cli("newer", str(f), "2026.12.25-133").returncode == 0
    f.write_text("{not json")
    r = run_cli("newer", str(f), "2026.12.25-131")
    assert r.returncode == 2 and r.stderr.startswith("Error:") and "Traceback" not in r.stderr
    f.write_text(json.dumps({"builds": [{"id": "nonsense"}]}))
    assert run_cli("newer", str(f), "2026.12.25-131").returncode == 2
    assert run_cli("newer", str(tmp_path / "missing.json"), "2026.12.25-131").returncode == 0   # no file: no builds yet


def test_has_and_newest_read_a_channels_builds(tmp_path):
    f = tmp_path / "builds.json"
    f.write_text(json.dumps({"builds": [build("2026.12.25-132"), build("2026.12.25-131")]}))
    assert run_cli("has", str(f), "2026.12.25-131").returncode == 0
    assert run_cli("has", str(f), "2026.12.25-130").returncode == 1
    assert run_cli("newest", str(f)).stdout == "2026.12.25-132\n"
    empty = tmp_path / "empty.json"
    assert run_cli("newest", str(empty)).stdout == "" and run_cli("newest", str(empty)).returncode == 0
    assert run_cli("prune", str(f), "--keep", "1", "--now", "2026-12-25T12:00:00Z").returncode == 2   # --now needs --soak-days
