"""scripts/release/publish.sh against a pretend GitHub: what a channel holds after each publish, and what stops one.

The pretend `gh` keeps releases as folders (STORE/TAG/ASSET) and answers the few commands publish.sh uses the way gh does,
including its refusal to upload a name that is already there without --clobber. What only the real GitHub can show is
left to the first publish of the release workflow."""
import json
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PUBLISH = ROOT / "scripts" / "release" / "publish.sh"
DEV_KEY = ROOT / "scripts" / "release" / "dev-key.sh"

pytestmark = pytest.mark.skipif(not shutil.which("gpg"), reason="needs gpg")

FAKE_GH = textwrap.dedent('''\
    #!/usr/bin/env python3
    import fnmatch, os, shutil, sys
    from pathlib import Path
    store = Path(os.environ["STORE"])
    log = store / "log"
    args = sys.argv[1:]
    def note(*words):
        with open(log, "a") as f:
            f.write(" ".join(words) + "\\n")
    def take(name):
        """Remove --name VALUE from args and return VALUE."""
        if name in args:
            i = args.index(name)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return None
    def has(name):
        if name in args:
            args.remove(name)
            return True
        return False
    take("--repo")
    if args[:2] == ["release", "view"]:
        sys.exit(0 if (store / args[2]).is_dir() else 1)
    if args[:2] == ["release", "create"]:
        tag = args[2]
        if (store / tag).exists():
            sys.exit("release already exists")
        (store / tag).mkdir()
        note("create", tag, *[a for a in args[3:] if a.startswith("--") and a not in ("--notes", "--title", "--target")])
        sys.exit(0)
    if args[:2] == ["release", "upload"]:
        tag = args[2]
        clobber = has("--clobber")
        if not (store / tag).is_dir():
            sys.exit("no such release")
        for f in args[3:]:
            name = os.path.basename(f.split("#")[0])
            dest = store / tag / name
            if dest.exists() and not clobber:
                sys.exit(f"a release asset under the same name already exists: {name}")
            shutil.copyfile(f.split("#")[0], dest)
            note("upload", tag, name, "clobber" if clobber else "")
        sys.exit(0)
    if args[:2] == ["release", "download"]:
        tag = args[2]
        pattern = take("--pattern")
        out = Path(take("--dir"))
        has("--clobber")
        failing = os.environ.get("FAIL_DOWNLOAD", "")
        if failing and fnmatch.fnmatch(pattern, failing):
            n = Path(os.environ["STORE"] + "-failed")
            tries = int(n.read_text()) if n.exists() else 0
            if tries < int(os.environ.get("FAIL_TIMES", "99")):
                n.write_text(str(tries + 1))
                note("download-failed", tag, pattern)
                sys.exit("HTTP 502: bad gateway")
        got = [p for p in sorted((store / tag).iterdir()) if fnmatch.fnmatch(p.name, pattern)] if (store / tag).is_dir() else []
        if not got:
            sys.exit("no assets match the file pattern")
        for p in got:
            shutil.copyfile(p, out / p.name)
        sys.exit(0)
    if args[:2] == ["release", "delete-asset"]:
        tag, name = args[2], args[3]
        (store / tag / name).unlink()
        note("delete", tag, name)
        sys.exit(0)
    if args[0] == "api":
        path = args[1]
        if "/releases/tags/" in path:
            tag = path.rsplit("/", 1)[1]
            if not (store / tag).is_dir():
                sys.exit("gh: Not Found (HTTP 404)")
            print(tag)
            sys.exit(0)
        if "/assets" in path:
            tag = path.split("/releases/")[1].split("/")[0]
            print("\\n".join(sorted(p.name for p in (store / tag).iterdir())))
            sys.exit(0)
    sys.exit("fake gh: not supported: " + " ".join(sys.argv[1:]))
''')


@pytest.fixture
def world(tmp_path):
    key = tmp_path / "k"
    fpr = subprocess.run([str(DEV_KEY), str(key)], check=True, capture_output=True, text=True).stdout.strip().splitlines()[-1]
    store = tmp_path / "store"
    store.mkdir()
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    gh = bin_ / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "STORE": str(store), "GITHUB_REPOSITORY": "acme/bombadil",
           "BOMBADIL_KEYRING_ASC": str(key / "public.asc"), "GNUPGHOME": str(key / "gnupg")}
    return {"tmp": tmp_path, "key": key, "fpr": fpr, "store": store, "env": env}


def sign(world, path):
    subprocess.run(["gpg", "--batch", "--yes", "--quiet", "--detach-sign", "--local-user", world["fpr"], "--output", f"{path}.sig", str(path)],
                   check=True, env=world["env"])


def make_repo(world, name, release, keyring="bombadil-keyring-20261225-1-any.pkg.tar.zst", salt="a", db_salt=None):
    """A repository directory the way scripts/build-package.sh leaves it, with files that are not real packages."""
    d = world["tmp"] / name
    d.mkdir()
    ver = f"2026.12.25-{release}"
    files = {f"bombadil-{ver}-any.pkg.tar.zst": f"package {ver} {salt}", keyring: f"keyring {salt}",
             "bombadil.db.tar.zst": f"db of {ver} {db_salt or salt}", "bombadil.files.tar.zst": f"files of {ver} {db_salt or salt}"}
    # The build reuses the packages that are published, signature too (BOMBADIL_REUSE_DIR); repo-add makes the databases
    # again every time, so a database of the same text is a new file only when db_salt says so.
    shared = world.setdefault("shared", {})
    for n, text in files.items():
        reuse = n.endswith(".pkg.tar.zst")
        if reuse and (n, text) in shared:
            shutil.copyfile(shared[(n, text)], d / n)
            shutil.copyfile(f"{shared[(n, text)]}.sig", f"{d / n}.sig")
            continue
        (d / n).write_text(text)
        sign(world, d / n)
        if reuse:
            shared[(n, text)] = d / n
    (d / "bombadil.db").symlink_to("bombadil.db.tar.zst")
    (d / "bombadil.db.sig").symlink_to("bombadil.db.tar.zst.sig")
    (d / "bombadil.files").symlink_to("bombadil.files.tar.zst")
    (d / "bombadil.files.sig").symlink_to("bombadil.files.tar.zst.sig")
    return d


def run(world, *args, **env):
    return subprocess.run([str(PUBLISH), *args], capture_output=True, text=True,
                          env={**world["env"], "BOMBADIL_COMMIT": "d" * 40, **env})


def assets(world, tag):
    return sorted(p.name for p in (world["store"] / tag).iterdir())


def builds(world, tag):
    return json.loads((world["store"] / tag / "builds.json").read_text())["builds"]


def test_a_build_makes_the_testing_release_and_puts_the_packages_and_real_copies_of_the_databases_in_it(world):
    r = run(world, "build", str(make_repo(world, "r1", 131)))
    assert r.returncode == 0, r.stderr
    names = assets(world, "testing")
    assert "bombadil-2026.12.25-131-any.pkg.tar.zst" in names and "bombadil-2026.12.25-131-any.pkg.tar.zst.sig" in names
    assert "bombadil-keyring-20261225-1-any.pkg.tar.zst.sig" in names
    for n in ("bombadil.db", "bombadil.db.sig", "bombadil.files", "bombadil.files.sig", "builds.json",
              "repo-2026.12.25-131.db.tar.zst", "repo-2026.12.25-131.files.tar.zst.sig"):
        assert n in names, n
    # The database is the file itself and not a link to it, and it is the signed one.
    assert (world["store"] / "testing" / "bombadil.db").read_text() == "db of 2026.12.25-131 a"
    assert (world["store"] / "testing" / "bombadil.db.sig").read_bytes() == (world["tmp"] / "r1" / "bombadil.db.tar.zst.sig").read_bytes()
    entry = builds(world, "testing")[0]
    assert entry["id"] == "2026.12.25-131" and entry["commit"] == "d" * 40
    assert entry["package"] == "bombadil-2026.12.25-131-any.pkg.tar.zst"
    assert "create testing --prerelease --latest=false" in (world["store"] / "log").read_text()


def test_the_next_build_adds_its_files_keeps_the_last_ones_and_moves_the_database(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    r = run(world, "build", str(make_repo(world, "r2", 132)))
    assert r.returncode == 0, r.stderr
    names = assets(world, "testing")
    assert "bombadil-2026.12.25-131-any.pkg.tar.zst" in names and "bombadil-2026.12.25-132-any.pkg.tar.zst" in names
    assert (world["store"] / "testing" / "bombadil.db").read_text() == "db of 2026.12.25-132 a"
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-132", "2026.12.25-131"]


def test_the_package_files_go_up_before_the_database_that_names_them(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    lines = [ln.split() for ln in (world["store"] / "log").read_text().splitlines() if ln.startswith("upload")]
    order = [ln[2] for ln in lines]
    assert order.index("bombadil-2026.12.25-131-any.pkg.tar.zst") < order.index("bombadil.db")
    assert order.index("bombadil.db") < order.index("builds.json")
    assert [ln[3] for ln in lines if ln[2] == "bombadil.db"] == ["clobber"]
    assert [ln[3:] for ln in lines if ln[2].startswith("bombadil-2026")] == [[]] * 2


def test_a_file_that_is_published_is_never_replaced_by_one_with_other_bytes(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    db_before = (world["store"] / "testing" / "bombadil.db").read_text()
    r = run(world, "build", str(make_repo(world, "r2", 132, salt="b")))   # the same keyring name, other bytes
    assert r.returncode != 0
    assert "never changes under its name" in r.stderr
    assert (world["store"] / "testing" / "bombadil.db").read_text() == db_before
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-131"]


def test_a_build_that_is_older_than_the_channel_publishes_nothing(world):
    run(world, "build", str(make_repo(world, "r2", 132)))
    before = assets(world, "testing")
    r = run(world, "build", str(make_repo(world, "r1", 131)))
    assert r.returncode == 0
    assert "does not go back" in r.stdout
    assert assets(world, "testing") == before


def test_the_same_build_again_is_a_repeat_and_changes_nothing(world):
    repo = make_repo(world, "r1", 131)
    run(world, "build", str(repo))
    r = run(world, "build", str(repo))
    assert r.returncode == 0, r.stderr
    assert len(builds(world, "testing")) == 1


def test_a_file_changed_after_it_was_signed_is_not_published(world):
    repo = make_repo(world, "r1", 131)
    (repo / "bombadil-2026.12.25-131-any.pkg.tar.zst").write_text("not what was signed")
    r = run(world, "build", str(repo))
    assert r.returncode != 0
    assert not (world["store"] / "testing").exists() or "bombadil.db" not in assets(world, "testing")


def test_a_repository_signed_by_a_key_the_keyring_does_not_hold_is_not_published(world):
    repo = make_repo(world, "r1", 131)
    other = world["tmp"] / "other"
    fpr = subprocess.run([str(DEV_KEY), str(other)], check=True, capture_output=True, text=True).stdout.strip().splitlines()[-1]
    for f in repo.glob("*.sig"):
        if not f.is_symlink():
            f.unlink()
    for n in ("bombadil-2026.12.25-131-any.pkg.tar.zst", "bombadil-keyring-20261225-1-any.pkg.tar.zst", "bombadil.db.tar.zst", "bombadil.files.tar.zst"):
        subprocess.run(["gpg", "--batch", "--quiet", "--detach-sign", "--local-user", fpr, "--output", f"{repo / n}.sig", str(repo / n)],
                       check=True, env={**world["env"], "GNUPGHOME": str(other / "gnupg")})
    r = run(world, "build", str(repo))
    assert r.returncode != 0


def test_a_channel_keeps_its_newest_builds_and_deletes_the_files_of_older_ones(world):
    for rel in (131, 132, 133):
        assert run(world, "build", str(make_repo(world, f"r{rel}", rel)), BOMBADIL_KEEP_BUILDS="2").returncode == 0
    names = assets(world, "testing")
    assert "bombadil-2026.12.25-131-any.pkg.tar.zst" not in names
    assert "repo-2026.12.25-131.db.tar.zst" not in names
    assert "bombadil-2026.12.25-132-any.pkg.tar.zst" in names and "bombadil-2026.12.25-133-any.pkg.tar.zst" in names
    assert "bombadil-keyring-20261225-1-any.pkg.tar.zst" in names
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-133", "2026.12.25-132"]


def test_promoting_a_build_gives_stable_that_builds_own_database_even_when_testing_has_moved_on(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    run(world, "build", str(make_repo(world, "r2", 132)))
    r = run(world, "promote", "2026.12.25-131")
    assert r.returncode == 0, r.stderr
    store = world["store"]
    assert (store / "stable" / "bombadil.db").read_text() == "db of 2026.12.25-131 a"
    assert (store / "stable" / "bombadil.db.sig").read_bytes() == (store / "testing" / "repo-2026.12.25-131.db.tar.zst.sig").read_bytes()
    assert "bombadil-2026.12.25-132-any.pkg.tar.zst" not in assets(world, "stable")
    entry = builds(world, "stable")[0]
    assert entry["id"] == "2026.12.25-131" and entry["commit"] == "d" * 40 and entry["promoted_at"].endswith("Z")
    log = (store / "log").read_text()
    assert "create stable --latest=false" in log and "--prerelease" not in log.split("create stable")[1].splitlines()[0]
    # The packages in stable are the very files of testing.
    n = "bombadil-2026.12.25-131-any.pkg.tar.zst"
    assert (store / "stable" / n).read_bytes() == (store / "testing" / n).read_bytes()


def test_stable_does_not_go_back_to_an_older_build(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    run(world, "build", str(make_repo(world, "r2", 132)))
    assert run(world, "promote", "2026.12.25-132").returncode == 0
    r = run(world, "promote", "2026.12.25-131")
    assert r.returncode == 0 and "does not go back" in r.stdout
    assert (world["store"] / "stable" / "bombadil.db").read_text() == "db of 2026.12.25-132 a"


def test_a_build_that_testing_does_not_hold_cannot_be_promoted(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    r = run(world, "promote", "2026.12.25-999")
    assert r.returncode != 0
    assert not (world["store"] / "stable").exists()


def test_a_promoted_build_that_was_tampered_with_in_testing_is_not_published(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    (world["store"] / "testing" / "bombadil-2026.12.25-131-any.pkg.tar.zst").write_text("swapped")
    r = run(world, "promote", "2026.12.25-131")
    assert r.returncode != 0
    assert "bombadil.db" not in (assets(world, "stable") if (world["store"] / "stable").exists() else [])


def fail_downloads(of, times=99, **env):
    return {"FAIL_DOWNLOAD": of, "FAIL_TIMES": str(times), "BOMBADIL_RETRY_SLEEP": "0", **env}


def snapshot(world, tag):
    return {n: (world["store"] / tag / n).read_bytes() for n in assets(world, tag)}


def test_a_run_that_is_made_again_for_a_build_that_testing_names_changes_nothing_even_though_repo_add_made_other_databases(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    before = snapshot(world, "testing")
    r = run(world, "build", str(make_repo(world, "r1-again", 131, db_salt="other")))   # the same packages, new databases
    assert r.returncode == 0, r.stderr
    assert "holds the build 2026.12.25-131 already" in r.stdout
    assert snapshot(world, "testing") == before


def test_a_run_that_is_made_again_with_another_package_under_the_same_name_is_refused(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    r = run(world, "build", str(make_repo(world, "r1-again", 131, salt="b")))
    assert r.returncode != 0
    assert "never changes under its name" in r.stderr


def test_a_run_that_stopped_after_the_databases_went_up_and_before_builds_json_goes_on_where_it_stopped(world):
    repo = make_repo(world, "r1", 131)
    run(world, "build", str(repo))
    # Make it look as if builds.json was never written, and the databases of the build are from an earlier try.
    (world["store"] / "testing" / "builds.json").unlink()
    (world["store"] / "testing" / "repo-2026.12.25-131.db.tar.zst").write_text("an earlier try")
    r = run(world, "build", str(make_repo(world, "r1-again", 131, db_salt="other")))
    assert r.returncode == 0, r.stderr
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-131"]
    assert (world["store"] / "testing" / "repo-2026.12.25-131.db.tar.zst").read_text() == "db of 2026.12.25-131 other"


def test_a_failed_download_of_builds_json_is_an_error_and_the_channel_is_left_as_it_was(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    run(world, "build", str(make_repo(world, "r2", 132)))
    before = snapshot(world, "testing")
    r = run(world, "build", str(make_repo(world, "r3", 133)), **fail_downloads("builds.json"))
    assert r.returncode != 0
    assert "cannot download builds.json" in r.stderr
    assert snapshot(world, "testing") == before
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-132", "2026.12.25-131"]


def test_a_download_that_fails_once_is_tried_again(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    r = run(world, "build", str(make_repo(world, "r2", 132)), **fail_downloads("builds.json", times=1))
    assert r.returncode == 0, r.stderr
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-132", "2026.12.25-131"]


def test_a_builds_json_that_cannot_be_read_is_an_error_and_not_a_later_build(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    (world["store"] / "testing" / "builds.json").write_text("{not json")
    before = snapshot(world, "testing")
    r = run(world, "build", str(make_repo(world, "r2", 132)))
    assert r.returncode != 0
    assert "does not go back" not in r.stdout
    assert "nothing is changed" in r.stderr
    assert snapshot(world, "testing") == before


def test_stable_is_not_moved_back_when_its_builds_json_cannot_be_downloaded(world):
    for rel in (131, 132):
        run(world, "build", str(make_repo(world, f"r{rel}", rel)))
    assert run(world, "promote", "2026.12.25-132").returncode == 0
    before = snapshot(world, "stable")
    r = run(world, "promote", "2026.12.25-131", **fail_downloads("builds.json", times=99))
    assert r.returncode != 0
    assert snapshot(world, "stable") == before
    assert (world["store"] / "stable" / "bombadil.db").read_text() == "db of 2026.12.25-132 a"


def test_promoting_again_a_build_that_stable_holds_changes_nothing(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    assert run(world, "promote", "2026.12.25-131").returncode == 0
    before = snapshot(world, "stable")
    r = run(world, "promote", "2026.12.25-131")
    assert r.returncode == 0, r.stderr
    assert "holds the build 2026.12.25-131 already" in r.stdout
    assert snapshot(world, "stable") == before


def test_testing_keeps_the_newest_build_that_is_old_enough_to_promote_however_many_came_after(world):
    run(world, "build", str(make_repo(world, "r131", 131)), BOMBADIL_NOW="2026-12-20T06:00:00Z", BOMBADIL_KEEP_BUILDS="2")
    for rel in (132, 133, 134):
        r = run(world, "build", str(make_repo(world, f"r{rel}", rel)), BOMBADIL_NOW="2026-12-24T06:00:00Z", BOMBADIL_KEEP_BUILDS="2")
        assert r.returncode == 0, r.stderr
    assert [b["id"] for b in builds(world, "testing")] == ["2026.12.25-134", "2026.12.25-133", "2026.12.25-131"]
    names = assets(world, "testing")
    assert "bombadil-2026.12.25-131-any.pkg.tar.zst" in names and "bombadil-2026.12.25-132-any.pkg.tar.zst" not in names


def test_stable_keeps_only_the_newest_builds_by_count(world):
    for rel in (131, 132, 133):
        run(world, "build", str(make_repo(world, f"r{rel}", rel)), BOMBADIL_NOW="2026-12-20T06:00:00Z")
        assert run(world, "promote", f"2026.12.25-{rel}", BOMBADIL_KEEP_BUILDS="2", BOMBADIL_NOW="2026-12-24T06:00:00Z").returncode == 0
    assert [b["id"] for b in builds(world, "stable")] == ["2026.12.25-133", "2026.12.25-132"]


def test_a_build_without_the_package_the_workflow_names_is_refused_with_a_message(world):
    d = make_repo(world, "r1", 131)
    (d / "bombadil-2026.12.25-131-any.pkg.tar.zst").rename(d / "bombadil-2026.12.25-131-x86_64.pkg.tar.zst")
    r = run(world, "build", str(d))
    assert r.returncode != 0 and "holds no bombadil package" in r.stderr


FETCH = ROOT / "scripts" / "release" / "fetch-published.sh"


def fetch(world, dest, *args, **env):
    return subprocess.run([str(FETCH), str(dest), *args], capture_output=True, text=True, env={**world["env"], **env})


def test_the_published_packages_of_a_channel_are_fetched_with_their_signatures_and_nothing_else(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    r = fetch(world, world["tmp"] / "pub")
    assert r.returncode == 0, r.stderr
    got = sorted(p.name for p in (world["tmp"] / "pub").iterdir())
    assert got == ["bombadil-2026.12.25-131-any.pkg.tar.zst", "bombadil-2026.12.25-131-any.pkg.tar.zst.sig",
                   "bombadil-keyring-20261225-1-any.pkg.tar.zst", "bombadil-keyring-20261225-1-any.pkg.tar.zst.sig"]


def test_a_channel_that_does_not_exist_yet_has_nothing_and_that_is_not_an_error(world):
    r = fetch(world, world["tmp"] / "pub")
    assert r.returncode == 0 and "Nothing is published yet" in r.stdout
    assert list((world["tmp"] / "pub").iterdir()) == []


def test_a_download_that_fails_is_an_error_and_not_an_empty_folder(world):
    run(world, "build", str(make_repo(world, "r1", 131)))
    r = fetch(world, world["tmp"] / "pub", **fail_downloads("bombadil-*"))
    assert r.returncode != 0 and "cannot download" in r.stderr
