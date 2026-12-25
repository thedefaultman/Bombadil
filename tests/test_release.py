"""The release scripts: the signing key, the signed repository, the keyring package and the channel.

Nothing here needs pacman, makepkg, a container or a network. The scripts run for real, in bash, against keys that GnuPG
makes in folders of the test: pieces of scripts/build-package.sh (stage_tree, keyring_files, signing_setup) are sourced
the way tests/test_packaging.py sources them, verify_signing is cut out of scripts/build-iso.sh the way verify_package is,
and the scriptlet and the PKGBUILD of bombadil-keyring run on fake roots. Real pacman checking real signatures is
tests/repo/e2e.sh, in a container. Tests that need GnuPG skip, with the reason, where it is not installed.

A GnuPG home has to sit at a short path (gpg-agent's socket path has a limit of about 100 characters, and dev-key.sh
refuses a longer one), so the keys and the scratch folders of this file are made under /tmp and not under pytest's
tmp_path, whose names are made from the test's name.
"""

import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from payload import PAYLOAD, ROOT

BUILD_PACKAGE = ROOT / "scripts/build-package.sh"
BUILD_ISO = ROOT / "scripts/build-iso.sh"
RELEASE_DIR = ROOT / "scripts/release"
DEV_KEY = RELEASE_DIR / "dev-key.sh"
MAKE_KEY = RELEASE_DIR / "make-signing-key.sh"
VERIFY_REPO = RELEASE_DIR / "verify-repo.sh"
KEYRING = ROOT / "packaging/bombadil-keyring"
KEYRING_PKGBUILD = KEYRING / "PKGBUILD"
KEYRING_INSTALL = KEYRING / "bombadil-keyring.install"
BOMBADIL_PKGBUILD = ROOT / "packaging/bombadil/PKGBUILD"
CHANNEL_CMD = PAYLOAD / "usr/bin/bombadil-channel"
CHANNEL_FILE = PAYLOAD / "etc/pacman.d/bombadil-channel"
CONF_FILE = PAYLOAD / "etc/pacman.d/bombadil.conf"

URL = "https://example.com/acme/bombadil/releases/download"
VERSION_LINE = "2026.12.01 (abc1234)"
# 2026-12-01 00:20 UTC: still 30 November for a host ten hours west of UTC.
EPOCH = "1796084400"
FPR = re.compile(r"^[0-9A-F]{40}$")
KEYRING_FILES = ("bombadil.gpg", "bombadil-trusted", "bombadil-revoked")
REPO_FILES = ("bombadil-2026.12.01-1-any.pkg.tar.zst", "bombadil-keyring-20261201-1-any.pkg.tar.zst",
              "bombadil.db.tar.zst", "bombadil.files.tar.zst")

GPG = shutil.which("gpg")


def _gpg_version() -> tuple[int, int]:
    if GPG is None or shutil.which("gpgconf") is None:
        return (0, 0)
    first = subprocess.run([GPG, "--version"], capture_output=True, text=True, check=False).stdout.split("\n")[0]
    m = re.search(r"(\d+)\.(\d+)", first)
    return (int(m[1]), int(m[2])) if m else (0, 0)


needs_gpg = pytest.mark.skipif(_gpg_version() < (2, 2),
                               reason="needs GnuPG 2.2 or newer (gpg and gpgconf are not installed)")
SHELLCHECK = shutil.which("shellcheck")
needs_shellcheck = pytest.mark.skipif(SHELLCHECK is None, reason="shellcheck is not installed")

# The tools the scripts call, and gpg wherever this machine keeps it, and nothing else of the machine's environment.
TOOLS = ":".join(dict.fromkeys([*([str(Path(GPG).parent)] if GPG else []), "/usr/bin", "/bin"]))


def run(cmd: list, *, env: dict | None = None, **kw) -> subprocess.CompletedProcess:
    full = {"PATH": TOOLS, "HOME": "/nonexistent", "LC_ALL": "C", **(env or {})}
    return subprocess.run([str(c) for c in cmd], env=full, capture_output=True, text=True, check=False, **kw)


def bash(script: str, *args, env: dict | None = None) -> subprocess.CompletedProcess:
    return run(["bash", "-c", script, "_", *args], env=env)


def git_mode(path: Path) -> str:
    """The mode git holds for a tracked file; the file's own when git does not know it (not committed yet)."""
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", "--", str(path)], capture_output=True, text=True,
                       check=False)
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.split()[0]
    return "100755" if os.access(path, os.X_OK) else "100644"


def sha_of(*paths: Path) -> str:
    digest = hashlib.sha256()
    for p in paths:
        digest.update(Path(p).read_bytes())
    return digest.hexdigest()


# -- folders at a short path, and GnuPG ------------------------------------------------------------------------------------

def stop_agents(tree: Path) -> None:
    """Stops the gpg-agent of every GnuPG home under tree, so no test leaves a process behind."""
    if shutil.which("gpgconf") is None:
        return
    homes = {p.parent for p in tree.rglob("private-keys-v1.d")} | {p.parent for p in tree.rglob("gpg-agent.conf")}
    for home in homes:
        subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"], capture_output=True, check=False)


@pytest.fixture(scope="session")
def short_root():
    base = Path("/tmp") if Path("/tmp").is_dir() and os.access("/tmp", os.W_OK) else Path(tempfile.gettempdir())
    root = Path(tempfile.mkdtemp(prefix="br", dir=base))
    yield root
    stop_agents(root)
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def work(short_root):
    """A folder of this test's own, at a short path."""
    path = Path(tempfile.mkdtemp(prefix="w", dir=short_root))
    yield path
    stop_agents(path)
    shutil.rmtree(path, ignore_errors=True)


def make_home(base: Path, name: str) -> Path:
    home = base / name
    home.mkdir(parents=True)
    home.chmod(0o700)
    (home / "gpg-agent.conf").write_text("allow-loopback-pinentry\n")
    return home


def gpg(home: Path, *args, faked: str | None = None, input: str | None = None, check: bool = True,
        batch: bool = True) -> subprocess.CompletedProcess:
    """gpg in a home of its own, with no passphrase anywhere (faked: a time, YYYYMMDDTHHMMSS, for gpg to take for now)."""
    cmd = ["gpg", "--batch" if batch else "--no-tty", "--yes", "--quiet", "--pinentry-mode", "loopback",
           "--passphrase", ""]
    if faked:
        cmd += ["--faked-system-time", faked]
    r = run([*cmd, *args], env={"GNUPGHOME": str(home)}, input=input)
    assert not check or r.returncode == 0, r.stderr
    return r


def colons(text: str) -> list[list[str]]:
    return [line.split(":") for line in text.splitlines()]


def primary_fpr(home: Path, uid: str) -> str:
    rows = colons(gpg(home, "--with-colons", "--list-keys", uid).stdout)
    return next(r[9] for r in rows if r[0] == "fpr")


def show_keys(path: Path, scratch: Path) -> list[list[str]]:
    """The colon listing of a key file, read in a home that holds nothing."""
    home = scratch / "show"
    if not home.exists():
        make_home(scratch, "show")
    return colons(gpg(home, "--with-colons", "--show-keys", path).stdout)


def fingerprints(rows: list[list[str]]) -> list[str]:
    """The fingerprint of each primary key of a colon listing."""
    out, want = [], False
    for r in rows:
        if r[0] in ("pub", "sec"):
            want = True
        elif r[0] == "fpr" and want:
            out.append(r[9])
            want = False
    return out


@dataclass
class Key:
    fpr: str
    home: Path          # a GnuPG home that signs with it
    asc: Path           # the public key
    sign_time: str | None = None   # a key made in the past: a time at which it was valid, to sign at


def new_key(base: Path, name: str, *, usage: str = "cert,sign", expire: str = "never", subkey: str | None = None,
            subkey_expire: str = "2y", faked: str | None = None, sign_time: str | None = None) -> Key:
    """A key made by gpg in a home of its own: one primary key and, if asked, a signing subkey."""
    home = make_home(base, name)
    uid = f"Alex Example {name} <alex@example.com>"
    gpg(home, "--quick-generate-key", uid, "ed25519", usage, expire, faked=faked)
    fpr = primary_fpr(home, uid)
    if subkey:
        gpg(home, "--quick-add-key", fpr, "ed25519", subkey, subkey_expire, faked=faked)
    asc = base / f"{name}.asc"
    asc.write_text(gpg(home, "--armor", "--export", fpr).stdout)
    return Key(fpr, home, asc, sign_time)


def dev_key(base: Path, name: str) -> Key:
    """A key made by scripts/release/dev-key.sh."""
    r = run([DEV_KEY, base / name])
    assert r.returncode == 0, r.stderr
    return Key(r.stdout.strip(), base / name / "gnupg", base / name / "public.asc")


def revoke(key: Key) -> None:
    """Revokes the primary key in its home and writes the revoked public key over key.asc."""
    cert = key.home.parent / f"{key.fpr}.rev"
    # --gen-revoke asks its questions on the terminal, so they are answered through --command-fd: yes, no reason, no text, yes.
    r = gpg(key.home, "--output", cert, "--command-fd", "0", "--gen-revoke", key.fpr, input="y\n0\n\ny\n",
            batch=False)
    assert r.returncode == 0 and cert.exists(), r.stderr
    gpg(key.home, "--import", cert)
    key.asc.write_text(gpg(key.home, "--armor", "--export", key.fpr).stdout)


def sign_file(key: Key, path: Path, *, faked: str | None = None) -> None:
    gpg(key.home, "--detach-sign", "--local-user", key.fpr, "--output", f"{path}.sig", path,
        faked=faked or key.sign_time)


@pytest.fixture(scope="session")
def keys(short_root):
    """The keys the tests use: two development keys, a master with a signing subkey (signing from a home that holds only the
    subkey, as CI does), a key that has expired, and a key whose signing subkey has expired under a master that has not."""
    base = short_root / "keys"
    base.mkdir()
    a, b = dev_key(base, "a"), dev_key(base, "b")
    master = new_key(base, "master", usage="cert", subkey="sign")
    secret = gpg(master.home, "--armor", "--export-secret-subkeys", master.fpr).stdout
    signer = make_home(base, "signer")
    gpg(signer, "--import", input=secret)
    split = Key(master.fpr, signer, master.asc)
    past = "20200101T000000"
    expired = new_key(base, "expired", expire="1y", faked=past, sign_time="20200601T000000")
    subexpired = new_key(base, "subexpired", usage="cert", subkey="sign", subkey_expire="1y", faked=past,
                         sign_time="20200601T000000")
    yield {"a": a, "b": b, "split": split, "expired": expired, "subexpired": subexpired}
    stop_agents(base)


# -- a repository made by hand ---------------------------------------------------------------------------------------------

def make_repo(dest: Path) -> Path:
    """What repo-add and makepkg leave, with other contents: two packages, the two databases and their links, unsigned."""
    dest.mkdir(parents=True)
    for i, name in enumerate(REPO_FILES):
        (dest / name).write_bytes(bytes((i * 31 + j * 7) % 251 for j in range(3000)))
    (dest / "bombadil.db").symlink_to("bombadil.db.tar.zst")
    (dest / "bombadil.files").symlink_to("bombadil.files.tar.zst")
    return dest


def sign_repo(repo: Path, key: Key, names: tuple = REPO_FILES) -> Path:
    for name in names:
        sign_file(key, repo / name)
    if "bombadil.db.tar.zst" in names:
        (repo / "bombadil.db.sig").symlink_to("bombadil.db.tar.zst.sig")
    if "bombadil.files.tar.zst" in names:
        (repo / "bombadil.files.sig").symlink_to("bombadil.files.tar.zst.sig")
    return repo


def flip(path: Path, offset: int) -> None:
    data = bytearray(path.read_bytes())
    data[offset] ^= 1
    path.write_bytes(bytes(data))


@pytest.fixture(scope="session")
def signed_repo(short_root, keys):
    """A repository signed by key a: tests copy it."""
    return sign_repo(make_repo(short_root / "repo"), keys["a"])


def copy_repo(src: Path, dest: Path) -> Path:
    shutil.copytree(src, dest, symlinks=True)
    return dest


def verify(repo: Path, asc: Path, *, env: dict | None = None) -> subprocess.CompletedProcess:
    return run([VERIFY_REPO, repo, asc], env=env)


# ==================================================================================================================
# 1. build-package.sh: stage_tree writes where releases are published, keyring_files makes the three files
# ==================================================================================================================

def stage(dest: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return bash('source "$1"; stage_tree "$2" "$3"', BUILD_PACKAGE, dest, VERSION_LINE, env=env)


def non_comments(path: Path) -> list[str]:
    return [ln for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith("#")]


def test_the_channel_file_in_the_source_holds_a_placeholder_and_nothing_else_names_a_server():
    assert non_comments(CHANNEL_FILE) == ["Server = @RELEASES_URL@/stable"]
    assert CHANNEL_FILE.read_text().startswith("#")


def test_the_address_of_releases_is_written_into_the_channel_file_and_nowhere_else(tmp_path):
    r = stage(tmp_path / "s", {"BOMBADIL_RELEASES_URL": URL})
    assert r.returncode == 0, r.stderr
    channel = tmp_path / "s/etc/pacman.d/bombadil-channel"
    assert non_comments(channel) == [f"Server = {URL}/stable"]
    # Only the placeholder changed: the comments, the order and the ending are the source's, and so is the mode.
    assert channel.read_text() == CHANNEL_FILE.read_text().replace("@RELEASES_URL@", URL)
    assert stat.S_IMODE(channel.stat().st_mode) == stat.S_IMODE(CHANNEL_FILE.stat().st_mode)
    # The repository file does not name it: it includes the channel, which is the one place a person changes.
    assert URL not in (tmp_path / "s/etc/pacman.d/bombadil.conf").read_text()
    everything = "".join(p.read_text(errors="replace") for p in (tmp_path / "s/etc").rglob("*") if p.is_file())
    assert "@RELEASES_URL@" not in everything


@pytest.mark.parametrize("value", [
    "http://example.com/acme/releases",       # not https
    f"{URL}/",                                # a slash at the end
    "https://",                               # nothing after it
    "https:///",
    " ",                                      # nothing that is an address
    "/",
    "example.com/acme/releases",
    "HTTPS://example.com/acme/releases",      # pacman reads the scheme as it is written
])
def test_an_address_that_is_not_https_or_ends_in_a_slash_stops_the_build_and_says_so(tmp_path, value):
    r = stage(tmp_path / "s", {"BOMBADIL_RELEASES_URL": value})
    assert r.returncode == 1
    assert f"Error: BOMBADIL_RELEASES_URL must be an https address with no slash at the end, not {value}" in r.stderr
    # What the source holds is not shipped as if it were an address.
    assert not [ln for ln in non_comments(tmp_path / "s/etc/pacman.d/bombadil-channel") if URL in ln]


@pytest.mark.parametrize("value", [
    "https://example.com/a b",            # a space
    "https://example.com/a ",             # a space at the end, which a pasted variable can hold
    "https://example.com/a\n",            # so can a newline
    "https://example.com/a\\nb",          # a backslash and an n, which sed makes a line break of
    "https://example.com/a&b",            # sed puts what it matched in place of &
    "https://example.com/a|b",            # the character the substitution is delimited by
    "https://example.com/a'b",
])
def test_an_address_with_a_character_that_would_break_the_server_line_never_reaches_the_channel_file(tmp_path, value):
    r = stage(tmp_path / "s", {"BOMBADIL_RELEASES_URL": value})
    channel = tmp_path / "s/etc/pacman.d/bombadil-channel"
    assert r.returncode != 0, "a channel file with this address was shipped:\n" + channel.read_text()
    # The staged copy still holds the source's line and no half of an address.
    assert non_comments(channel) == ["Server = @RELEASES_URL@/stable"]


@pytest.mark.parametrize("env", [{}, {"BOMBADIL_RELEASES_URL": ""}])
def test_a_build_with_no_address_comments_the_server_line_out_and_names_no_server_on_the_internet(tmp_path, env):
    r = stage(tmp_path / "s", env)
    assert r.returncode == 0, r.stderr
    channel = tmp_path / "s/etc/pacman.d/bombadil-channel"
    text = channel.read_text()
    assert "@RELEASES_URL@" not in text and non_comments(channel) == []
    assert "# This build was made with no address to take releases from" in text
    # The comment that explains the file is still there, and so is the rest of the source's text.
    assert text.startswith(CHANNEL_FILE.read_text().split("Server")[0])
    # What the command says about such a computer.
    chan = run([CHANNEL_CMD], env={"BOMBADIL_ROOT": str(tmp_path / "s")})
    assert chan.returncode == 0 and "takes no releases from the internet" in chan.stdout


def test_the_channel_file_of_a_build_is_the_one_the_channel_command_reads_and_changes(tmp_path):
    assert stage(tmp_path / "s", {"BOMBADIL_RELEASES_URL": URL}).returncode == 0
    root = tmp_path / "s"
    assert run([CHANNEL_CMD], env={"BOMBADIL_ROOT": str(root)}).stdout == "stable\n"
    assert run([CHANNEL_CMD, "testing"], env={"BOMBADIL_ROOT": str(root)}).returncode == 0
    assert non_comments(root / "etc/pacman.d/bombadil-channel") == [f"Server = {URL}/testing"]
    assert run([CHANNEL_CMD, "stable"], env={"BOMBADIL_ROOT": str(root)}).returncode == 0
    channel = root / "etc/pacman.d/bombadil-channel"
    assert channel.read_text() == CHANNEL_FILE.read_text().replace("@RELEASES_URL@", URL)


def keyring_files(asc: Path, dest: Path, *, env: dict | None = None) -> subprocess.CompletedProcess:
    return bash('source "$1"; keyring_files "$2" "$3"', BUILD_PACKAGE, asc, dest, env=env)


def lines_of(path: Path) -> list[str]:
    return path.read_text().splitlines()


@needs_gpg
def test_keyring_files_makes_the_keyring_the_trusted_list_and_the_revoked_list_from_one_key(work, keys):
    key = keys["a"]
    r = keyring_files(key.asc, work / "k")
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in (work / "k").iterdir()) == sorted(KEYRING_FILES)
    assert r.stdout == f"{key.fpr}\n"
    # pacman-key --populate reads "FPR:LEVEL:" lines, and level 4 is full trust.
    assert lines_of(work / "k/bombadil-trusted") == [f"{key.fpr}:4:"]
    # The keyring is the key itself, in the binary form pacman-key imports.
    assert fingerprints(show_keys(work / "k/bombadil.gpg", work)) == [key.fpr]
    assert not (work / "k/bombadil.gpg").read_bytes().startswith(b"-----BEGIN")
    # Nothing is revoked in the source's own list: the file is there and empty, which pacman-key reads as none.
    assert (work / "k/bombadil-revoked").read_bytes() == b""


@needs_gpg
def test_a_master_key_with_a_subkey_is_trusted_by_its_master_fingerprint_only(work, keys):
    key = keys["split"]
    r = keyring_files(key.asc, work / "k")
    assert r.returncode == 0, r.stderr
    assert lines_of(work / "k/bombadil-trusted") == [f"{key.fpr}:4:"]
    listing = show_keys(work / "k/bombadil.gpg", work)
    assert [row[0] for row in listing].count("sub") == 1
    # The subkey rides in the keyring file (that is what signs), and its own fingerprint is not trusted on its own.
    sub_fpr = next(listing[i + 1][9] for i, row in enumerate(listing) if row[0] == "sub")
    assert sub_fpr != key.fpr and sub_fpr not in (work / "k/bombadil-trusted").read_text()


@needs_gpg
def test_two_keys_in_the_file_give_two_trusted_lines_and_the_keyring_holds_both(work, keys):
    both = work / "both.asc"
    both.write_text(keys["a"].asc.read_text() + keys["b"].asc.read_text())
    r = keyring_files(both, work / "k")
    assert r.returncode == 0, r.stderr
    wanted = {keys["a"].fpr, keys["b"].fpr}
    printed = r.stdout.split()
    assert set(printed) == wanted and len(printed) == 2
    trusted = lines_of(work / "k/bombadil-trusted")
    assert trusted == [f"{f}:4:" for f in printed] and all(re.fullmatch(r"[0-9A-F]{40}:4:", ln) for ln in trusted)
    assert set(fingerprints(show_keys(work / "k/bombadil.gpg", work))) == wanted


@needs_gpg
def test_a_key_that_has_expired_may_stay_in_the_file_beside_one_that_can_still_sign(work, keys):
    # How a key is replaced: the old one is still in the file while the new one starts to sign.
    both = work / "both.asc"
    both.write_text(keys["expired"].asc.read_text() + keys["a"].asc.read_text())
    r = keyring_files(both, work / "k")
    assert r.returncode == 0, r.stderr
    assert {ln.split(":")[0] for ln in lines_of(work / "k/bombadil-trusted")} == {keys["expired"].fpr, keys["a"].fpr}


def revoked_list(work: Path, text: str | None, asc: Path, *, name: str = "k") -> tuple[subprocess.CompletedProcess, list]:
    env = {}
    if text is not None:
        (work / "revoked").write_text(text)
        env["BOMBADIL_KEYRING_REVOKED"] = str(work / "revoked")
    r = keyring_files(asc, work / name, env=env)
    return r, lines_of(work / name / "bombadil-revoked") if r.returncode == 0 else []


@needs_gpg
def test_the_revoked_list_keeps_only_whole_fingerprints_and_drops_comments_and_everything_else(work, keys):
    good = "0123456789ABCDEF0123456789ABCDEF01234567"
    also = "fedcba9876543210fedcba9876543210fedcba98"
    text = "\n".join([
        "# Fingerprints of keys that must no longer be trusted.", "", good,
        f"# {good}",                 # a fingerprint in a comment
        "0123456789ABCDEF",          # too short
        good + "0",                  # too long
        good[:-1] + "G",             # not hex
        f"{good} # leaked",          # a comment after it
        f" {good}",                  # a space before it
        " ".join(good[i:i + 4] for i in range(0, 40, 4)),   # the groups of four that gpg prints
        also,
    ]) + "\n"
    r, revoked = revoked_list(work, text, keys["a"].asc)
    assert r.returncode == 0, r.stderr
    assert revoked == [good, also]
    # A list of nothing but comments is an empty file, and a file that is not there is an empty list too.
    r, revoked = revoked_list(work, "# nothing is revoked\n", keys["a"].asc, name="k2")
    assert r.returncode == 0 and revoked == [] and (work / "k2/bombadil-revoked").exists()
    r = keyring_files(keys["a"].asc, work / "k3", env={"BOMBADIL_KEYRING_REVOKED": str(work / "no-such-file")})
    assert r.returncode == 0 and (work / "k3/bombadil-revoked").read_bytes() == b""


@needs_gpg
def test_with_no_other_list_the_revoked_list_is_the_one_the_package_ships(work, keys):
    r = keyring_files(keys["a"].asc, work / "k")
    assert r.returncode == 0, r.stderr
    shipped = [ln for ln in lines_of(KEYRING / "revoked") if re.fullmatch(r"[0-9A-Fa-f]{40}", ln)]
    assert lines_of(work / "k/bombadil-revoked") == shipped


@needs_gpg
def test_keyring_files_refuses_a_file_that_is_not_there_or_empty_or_not_a_key_and_leaves_no_keyring(work, keys):
    (work / "empty.asc").write_text("")
    (work / "text.asc").write_text("This is not a key.\n")
    bad = [(work / "no-such-file.asc", "no key file"), (work / "empty.asc", "no key file"),
           (work / "text.asc", "is not a public key")]
    for i, (asc, message) in enumerate(bad):
        r = keyring_files(asc, work / f"k{i}")
        assert r.returncode == 1 and "Error: " in r.stderr and message in r.stderr, (asc, r.stderr)
        assert not (work / f"k{i}/bombadil.gpg").exists() and not (work / f"k{i}/bombadil-trusted").exists()
    # A signature is a valid OpenPGP file and holds no key.
    data = work / "data"
    data.write_text("data\n")
    sign_file(keys["a"], data)
    r = keyring_files(work / "data.sig", work / "ks")
    assert r.returncode == 1 and not (work / "ks/bombadil.gpg").exists()


@needs_gpg
@pytest.mark.parametrize("which", ["expired", "subexpired", "revoked"])
def test_keyring_files_refuses_a_key_with_nothing_left_that_can_sign(work, keys, which):
    # Expired (the whole key, or the signing subkey of a master that has not), or revoked: a keyring that could not verify
    # anything would be published as if it did.
    if which == "revoked":
        key = new_key(work, "doomed", subkey="sign")
        revoke(key)
        asc = key.asc
    else:
        asc = keys[which].asc
    r = keyring_files(asc, work / "k")
    assert r.returncode == 1
    assert f"Error: {asc} holds no key that can sign and is still valid" in r.stderr
    assert not (work / "k/bombadil.gpg").exists() and not (work / "k/bombadil-trusted").exists()


@needs_gpg
def test_keyring_files_leaves_no_scratch_folder_behind_whether_it_works_or_not(work, keys):
    tmp = work / "tmp"
    tmp.mkdir()
    (work / "text.asc").write_text("not a key\n")
    for asc in (keys["a"].asc, keys["expired"].asc, work / "text.asc"):
        keyring_files(asc, work / "k", env={"TMPDIR": str(tmp)})
    assert list(tmp.iterdir()) == []


# ==================================================================================================================
# 2. build-package.sh: signing_setup, what signs and what the keyring holds
# ==================================================================================================================

def fake_tree(work: Path, asc: Path | None = None, *, version: str | None = "matching") -> Path:
    """Enough of the repository for signing_setup, which finds it from where build-package.sh is: the scripts, and
    the keyring's folder with the key (asc) and the VERSION file that goes with it (matching, none, or the text given)."""
    tree = work / "t"
    (tree / "scripts/release").mkdir(parents=True)
    shutil.copy2(BUILD_PACKAGE, tree / "scripts/build-package.sh")
    for script in RELEASE_DIR.glob("*.sh"):
        shutil.copy2(script, tree / "scripts/release" / script.name)
    keyring = tree / "packaging/bombadil-keyring"
    keyring.mkdir(parents=True)
    shutil.copy2(KEYRING / "revoked", keyring / "revoked")
    if asc is not None:
        shutil.copy2(asc, keyring / "signing-key.asc")
        if version == "matching":
            digest = sha_of(keyring / "signing-key.asc", keyring / "revoked")
            (keyring / "VERSION").write_text(f"version=20261201\nsha256={digest}\n")
        elif version is not None:
            (keyring / "VERSION").write_text(version)
    return tree


def signing_setup(tree: Path, env: dict | None = None, *, epoch: str = EPOCH) -> tuple[subprocess.CompletedProcess, dict]:
    """signing_setup of the tree's own build-package.sh, called as build_package calls it (under set -e), and what it set
    (an empty dict when it stopped)."""
    script = ('source "$1"; signing_setup "$2"; '
              'printf "%s\\n" "$sign_key" "$sign_home" "$keyring_asc" "$keyring_ver"')
    r = bash(script, tree / "scripts/build-package.sh", epoch, env=env)
    got = r.stdout.splitlines()[-4:] if r.returncode == 0 else []
    return r, dict(zip(("sign_key", "sign_home", "keyring_asc", "keyring_ver"), got, strict=False))


def release_env(key: Key, **override) -> dict:
    """What the release workflow sets (a value of None is left out)."""
    env = {"BOMBADIL_RELEASE": "1", "BOMBADIL_SIGN_KEY": key.fpr, "BOMBADIL_GNUPGHOME": str(key.home),
           "BOMBADIL_RELEASES_URL": URL, **override}
    return {k: v for k, v in env.items() if v is not None}


@needs_gpg
def test_a_release_with_the_key_the_keyring_file_the_version_and_the_address_is_set_up(work, keys):
    key = keys["split"]    # CI holds the signing subkey and a stub of the master key, and that has to be enough
    tree = fake_tree(work, key.asc)
    r, got = signing_setup(tree, release_env(key))
    assert r.returncode == 0, r.stderr
    assert got == {"sign_key": key.fpr, "sign_home": str(key.home), "keyring_ver": "20261201",
                   "keyring_asc": str(tree / "packaging/bombadil-keyring/signing-key.asc")}
    assert "development key" not in r.stdout


@needs_gpg
def test_a_release_trusts_only_the_keyring_file_of_the_repository_whatever_else_is_set(work, keys):
    key = keys["a"]
    tree = fake_tree(work, key.asc)
    env = release_env(key, BOMBADIL_KEYRING_ASC=str(keys["b"].asc), BOMBADIL_KEYRING_PKGVER="99990101",
                      BOMBADIL_DEV_KEY_DIR=str(work / "dev"))
    r, got = signing_setup(tree, env)
    assert r.returncode == 0, r.stderr
    assert got["keyring_asc"] == str(tree / "packaging/bombadil-keyring/signing-key.asc")
    assert got["keyring_ver"] == "20261201"
    assert not (work / "dev").exists()


@needs_gpg
@pytest.mark.parametrize("missing, message", [
    ("BOMBADIL_SIGN_KEY", "Error: a release is signed, and BOMBADIL_SIGN_KEY is not set"),
    ("BOMBADIL_RELEASES_URL", "Error: a release must name where releases are published (BOMBADIL_RELEASES_URL)"),
])
def test_a_release_without_its_key_or_its_address_stops_and_says_which(work, keys, missing, message):
    tree = fake_tree(work, keys["a"].asc)
    r, _ = signing_setup(tree, release_env(keys["a"], **{missing: None}))
    assert r.returncode == 1 and message in r.stderr
    r, _ = signing_setup(tree, release_env(keys["a"], **{missing: ""}))
    assert r.returncode == 1 and message in r.stderr


@needs_gpg
def test_a_release_never_lists_the_host_of_a_test_vm(work, keys):
    tree = fake_tree(work, keys["a"].asc)
    r, _ = signing_setup(tree, release_env(keys["a"], BOMBADIL_DEV_SERVER="1"))
    assert r.returncode == 1
    assert "Error: a release never lists the host of a test VM, and BOMBADIL_DEV_SERVER is set" in r.stderr
    # The same build without it is fine, so it was that variable that stopped it.
    assert signing_setup(tree, release_env(keys["a"]))[0].returncode == 0


@needs_gpg
def test_a_release_with_no_signing_key_file_in_the_repository_stops_and_names_the_script_that_makes_it(work, keys):
    tree = fake_tree(work, None)
    r, _ = signing_setup(tree, release_env(keys["a"]))
    assert r.returncode == 1
    assert "a release is trusted through packaging/bombadil-keyring/signing-key.asc, and there is none" in r.stderr
    assert "scripts/release/make-signing-key.sh" in r.stderr
    # An empty file is none.
    tree = fake_tree(work / "e", None)
    (tree / "packaging/bombadil-keyring/signing-key.asc").write_text("")
    r, _ = signing_setup(tree, release_env(keys["a"]))
    assert r.returncode == 1 and "and there is none" in r.stderr


@needs_gpg
def test_a_release_whose_key_or_revoked_list_changed_without_its_version_stops_and_gives_the_new_digest(work, keys):
    key = keys["a"]
    for what in ("key", "revoked list"):
        tree = fake_tree(work / what.split()[0], key.asc)
        keyring = tree / "packaging/bombadil-keyring"
        if what == "key":
            (keyring / "signing-key.asc").write_text(keys["b"].asc.read_text())
        else:
            with (keyring / "revoked").open("a") as f:
                f.write("0123456789ABCDEF0123456789ABCDEF01234567\n")
        r, _ = signing_setup(tree, release_env(key))
        digest = sha_of(keyring / "signing-key.asc", keyring / "revoked")
        assert r.returncode == 1, what
        assert "Error: signing-key.asc or revoked changed and packaging/bombadil-keyring/VERSION did not" in r.stderr
        assert f"set its version to today and its sha256 to {digest}" in r.stderr
    # The digest it names is the one that makes the version file right.
    (keyring / "VERSION").write_text(f"version=20261202\nsha256={digest}\n")
    assert signing_setup(tree, release_env(key))[0].returncode == 0


@needs_gpg
@pytest.mark.parametrize("version", [None, "version=20261201\n", "version=20261201\nsha256=\n",
                                     "sha256=" + "0" * 64 + "\n"])
def test_a_release_with_no_usable_version_file_for_the_keyring_does_not_go_on(work, keys, version):
    tree = fake_tree(work, keys["a"].asc, version=version)
    r, got = signing_setup(tree, release_env(keys["a"]))
    assert r.returncode != 0 and got == {}


@needs_gpg
@pytest.mark.parametrize("value", [
    "lowercase", "short", "spaces", "keyid", "padded",
])
def test_a_signing_key_that_is_not_forty_capital_hex_digits_is_refused_in_a_release_and_in_a_test_build(work, keys,
                                                                                                         value):
    key = keys["a"]
    given = {"lowercase": key.fpr.lower(), "short": key.fpr[:39], "keyid": key.fpr[-16:], "padded": key.fpr + " ",
             "spaces": " ".join(key.fpr[i:i + 4] for i in range(0, 40, 4))}[value]
    tree = fake_tree(work, key.asc)
    test_build = {"BOMBADIL_SIGN_KEY": given, "BOMBADIL_GNUPGHOME": str(key.home), "BOMBADIL_KEYRING_ASC": str(key.asc)}
    for env in (release_env(key, BOMBADIL_SIGN_KEY=given), test_build):
        r, got = signing_setup(tree, env)
        assert r.returncode == 1 and got == {}
        assert ("Error: BOMBADIL_SIGN_KEY is the full fingerprint of the key, 40 capital hex digits, "
                f"and not {given}") in r.stderr


@needs_gpg
def test_a_gnupg_home_that_is_not_there_or_lacks_the_secret_of_the_key_is_refused_with_its_own_message(work, keys):
    key = keys["a"]
    tree = fake_tree(work, key.asc)
    nowhere = work / "nowhere"
    r, _ = signing_setup(tree, release_env(key, BOMBADIL_GNUPGHOME=str(nowhere)))
    assert r.returncode == 1
    assert (f"Error: the GnuPG home that holds the signing key ({nowhere}) is not there; "
            "set BOMBADIL_GNUPGHOME") in r.stderr
    # No home named at all is the same.
    r, _ = signing_setup(tree, release_env(key, BOMBADIL_GNUPGHOME=None))
    assert r.returncode == 1 and "is not there; set BOMBADIL_GNUPGHOME" in r.stderr
    # A home with another key's secret in it, an empty one, and one that holds only the public key of the right one.
    public_only = make_home(work, "public-only")
    gpg(public_only, "--import", key.asc)
    homes = (("another key", keys["b"].home), ("an empty home", make_home(work, "empty")), ("public only", public_only))
    for name, home in homes:
        r, got = signing_setup(tree, release_env(key, BOMBADIL_GNUPGHOME=str(home)))
        assert r.returncode == 1 and got == {}, name
        assert f"Error: there is no secret key {key.fpr} in {home}" in r.stderr, name


@needs_gpg
def test_a_build_that_is_not_a_release_makes_the_development_key_once_and_signs_with_it_ever_after(work):
    tree = fake_tree(work)
    dev = work / "dev"
    env = {"BOMBADIL_DEV_KEY_DIR": str(dev)}
    r, first = signing_setup(tree, env)
    assert r.returncode == 0, r.stderr
    fpr = first["sign_key"]
    assert FPR.match(fpr) and (dev / "fingerprint").read_text() == fpr + "\n"
    assert first["sign_home"] == str(dev / "gnupg") and first["keyring_asc"] == str(dev / "public.asc")
    assert f"Signing with the development key {fpr} in {dev}" in r.stdout and "this is not a release" in r.stdout
    stamp = (dev / "public.asc").stat().st_mtime_ns
    # The next build is another process and finds the key: the same one, the same files.
    r, second = signing_setup(tree, env)
    assert r.returncode == 0, r.stderr
    assert second == first and (dev / "public.asc").stat().st_mtime_ns == stamp


@needs_gpg
def test_a_build_with_no_folder_named_keeps_the_development_key_in_out_dev_signing_of_the_repository(work):
    tree = fake_tree(work)
    r, got = signing_setup(tree)
    assert r.returncode == 0, r.stderr
    dev = tree / "out/dev-signing"
    assert got["sign_home"] == str(dev / "gnupg") and got["keyring_asc"] == str(dev / "public.asc")
    assert (dev / "public.asc").is_file() and (dev / "gnupg").is_dir()


@needs_gpg
@pytest.mark.parametrize("zone", ["UTC", "UTC+10", "UTC-12"])
def test_the_keyring_of_a_test_build_is_versioned_by_the_utc_day_unless_a_version_is_given(work, zone):
    tree = fake_tree(work)
    env = {"BOMBADIL_DEV_KEY_DIR": str(work / "dev"), "TZ": zone}
    r, got = signing_setup(tree, env)
    assert r.returncode == 0, r.stderr
    assert got["keyring_ver"] == datetime.fromtimestamp(int(EPOCH), UTC).strftime("%Y%m%d") == "20261201"
    r, got = signing_setup(tree, {**env, "BOMBADIL_KEYRING_PKGVER": "99990101"})
    assert got["keyring_ver"] == "99990101"


@needs_gpg
def test_a_test_build_given_a_key_uses_it_and_the_keyring_file_it_is_given(work, keys):
    key = keys["b"]
    tree = fake_tree(work)
    env = {"BOMBADIL_SIGN_KEY": key.fpr, "BOMBADIL_GNUPGHOME": str(key.home), "BOMBADIL_KEYRING_ASC": str(key.asc)}
    r, got = signing_setup(tree, env)
    assert r.returncode == 0, r.stderr
    assert got["sign_key"] == key.fpr and got["sign_home"] == str(key.home) and got["keyring_asc"] == str(key.asc)
    assert "development key" not in r.stdout
    # With no file named, the keyring is the repository's key, and with none there a build that cannot be trusted stops.
    env.pop("BOMBADIL_KEYRING_ASC")
    r, got = signing_setup(tree, env)
    assert r.returncode == 1 and got == {}
    assert f"Error: no key file {tree}/packaging/bombadil-keyring/signing-key.asc for the keyring" in r.stderr
    # Its home may be the one gpg itself would use (GNUPGHOME).
    env = {"BOMBADIL_SIGN_KEY": key.fpr, "GNUPGHOME": str(key.home), "BOMBADIL_KEYRING_ASC": str(key.asc)}
    r, got = signing_setup(tree, env)
    assert r.returncode == 0 and got["sign_home"] == str(key.home)


# ==================================================================================================================
# 3. verify-repo.sh against small repositories made by hand
# ==================================================================================================================

@needs_gpg
def test_a_repository_whose_packages_and_databases_are_all_signed_by_the_key_verifies(work, keys, signed_repo):
    repo = copy_repo(signed_repo, work / "r")
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 0, r.stderr
    assert r.stdout == f"verified: 4 files in {repo} are signed by a key in {keys['a'].asc}\n" and r.stderr == ""


@needs_gpg
def test_a_signature_made_by_the_signing_subkey_of_the_master_key_in_the_keyring_verifies(work, keys):
    # What CI does: it holds the subkey (and a stub of the master key), and the keyring holds the master key.
    key = keys["split"]
    repo = sign_repo(make_repo(work / "r"), key)
    assert verify(repo, key.asc).returncode == 0
    # And the same repository is not good for a keyring that holds another key.
    assert verify(repo, keys["a"].asc).returncode == 1


@needs_gpg
def test_a_keyring_with_two_keys_verifies_what_either_of_them_signed(work, keys):
    both = work / "both.asc"
    both.write_text(keys["a"].asc.read_text() + keys["b"].asc.read_text())
    for who in ("a", "b"):
        repo = sign_repo(make_repo(work / who), keys[who])
        assert verify(repo, both).returncode == 0, who
    # Each file has its own signer.
    mixed = sign_repo(make_repo(work / "mixed"), keys["a"], REPO_FILES[:2])
    sign_repo(mixed, keys["b"], REPO_FILES[2:])
    r = verify(mixed, both)
    assert r.returncode == 0, r.stderr


@needs_gpg
@pytest.mark.parametrize("name", REPO_FILES)
def test_a_file_with_one_byte_changed_is_a_bad_signature_and_the_others_are_not_blamed(work, keys, signed_repo, name):
    repo = copy_repo(signed_repo, work / "r")
    flip(repo / name, 40)
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1
    assert r.stderr == f"BAD SIGNATURE  {name} (BADSIG)\n" and "verified" not in r.stdout


@needs_gpg
def test_a_signature_with_one_byte_changed_is_a_bad_signature(work, keys, signed_repo):
    repo = copy_repo(signed_repo, work / "r")
    flip(repo / "bombadil.db.tar.zst.sig", -1)
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1 and r.stderr.startswith("BAD SIGNATURE  bombadil.db.tar.zst") and r.stderr.count("\n") == 1


@needs_gpg
@pytest.mark.parametrize("name", REPO_FILES)
@pytest.mark.parametrize("how", ["missing", "empty"])
def test_a_file_with_no_signature_is_named_as_not_signed(work, keys, signed_repo, name, how):
    repo = copy_repo(signed_repo, work / "r")
    if how == "missing":
        (repo / f"{name}.sig").unlink()
    else:
        (repo / f"{name}.sig").write_bytes(b"")
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1 and r.stderr == f"NOT SIGNED  {name}\n"


@needs_gpg
def test_a_repository_with_no_signatures_at_all_names_every_file(work, keys):
    repo = make_repo(work / "r")
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1
    assert sorted(r.stderr.splitlines()) == sorted(f"NOT SIGNED  {n}" for n in REPO_FILES)


@needs_gpg
def test_a_repository_signed_by_a_key_that_is_not_in_the_keyring_is_a_bad_signature_for_every_file(work, keys):
    repo = sign_repo(make_repo(work / "r"), keys["b"])
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1
    lines = sorted(r.stderr.splitlines())
    assert len(lines) == 4, lines
    assert all(re.fullmatch(r"BAD SIGNATURE  \S+ \((ERRSIG|NO_PUBKEY)\)", ln) for ln in lines), lines
    assert [ln.split()[2] for ln in lines] == sorted(REPO_FILES)


@needs_gpg
def test_a_signature_that_belongs_to_another_file_is_a_bad_signature(work, keys, signed_repo):
    repo = copy_repo(signed_repo, work / "r")
    shutil.copyfile(repo / f"{REPO_FILES[1]}.sig", repo / f"{REPO_FILES[0]}.sig")
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1 and r.stderr == f"BAD SIGNATURE  {REPO_FILES[0]} (BADSIG)\n"


@needs_gpg
def test_the_keys_of_the_caller_do_not_count_only_the_keyring_file_it_is_given(work, keys, signed_repo):
    # The script reads the key file into a home of its own. A caller whose own home holds the signer's key gets no help.
    repo = copy_repo(signed_repo, work / "r")
    r = verify(repo, keys["b"].asc, env={"GNUPGHOME": str(keys["a"].home)})
    assert r.returncode == 1 and "BAD SIGNATURE" in r.stderr


@needs_gpg
@pytest.mark.parametrize("which", ["expired", "subexpired"])
def test_a_signature_by_a_key_that_has_expired_since_is_refused_even_though_it_was_good_when_made(work, keys, which):
    key = keys[which]
    repo = sign_repo(make_repo(work / "r"), key)
    r = verify(repo, key.asc)
    assert r.returncode == 1
    assert sorted(r.stderr.splitlines()) == sorted(f"KEY EXPIRED OR REVOKED  {n}" for n in REPO_FILES)
    # The only fault is the key's age: at the time they were made the very same signatures verify.
    then = make_home(work, "then")
    gpg(then, "--import", key.asc)
    for name in REPO_FILES:
        good = gpg(then, "--verify", repo / f"{name}.sig", repo / name, faked=key.sign_time, check=False)
        assert good.returncode == 0, name
    assert "verified" not in r.stdout


@needs_gpg
def test_a_signature_by_a_key_that_was_revoked_afterwards_is_refused(work):
    key = new_key(work, "leaked", subkey="sign")
    repo = sign_repo(make_repo(work / "r"), key)
    assert verify(repo, key.asc).returncode == 0
    revoke(key)
    r = verify(repo, key.asc)
    assert r.returncode == 1
    assert sorted(r.stderr.splitlines()) == sorted(f"KEY EXPIRED OR REVOKED  {n}" for n in REPO_FILES)


@needs_gpg
@pytest.mark.parametrize("link", ["bombadil.db", "bombadil.files"])
def test_a_repository_with_no_link_for_a_database_is_an_error_naming_it(work, keys, signed_repo, link):
    repo = copy_repo(signed_repo, work / "r")
    (repo / link).unlink()
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1 and r.stderr == f"Error: {repo} has no {link}\n"
    # A link to a file that is not there is no database either.
    repo = copy_repo(signed_repo, work / "dangling")
    (repo / f"{link}.tar.zst").unlink()
    (repo / f"{link}.tar.zst.sig").unlink()
    r = verify(repo, keys["a"].asc)
    assert r.returncode == 1 and f"Error: {repo} has no {link}\n" in r.stderr


@needs_gpg
def test_a_folder_with_nothing_of_bombadils_in_it_is_not_a_repository(work, keys):
    (work / "empty").mkdir()
    (work / "empty/notes.txt").write_text("not a package\n")
    r = verify(work / "empty", keys["a"].asc)
    assert r.returncode == 1 and r.stderr == f"Error: {work / 'empty'} holds no package or database\n"


@needs_gpg
def test_verify_repo_stops_with_status_2_for_a_wrong_call_and_a_keyring_it_cannot_use(work, keys, signed_repo):
    assert run([VERIFY_REPO]).returncode == 2
    r = verify(signed_repo, work / "no-such-key.asc")
    assert r.returncode == 2 and f"Error: no key file {work / 'no-such-key.asc'}" in r.stderr
    (work / "text.asc").write_text("not a key\n")
    r = verify(signed_repo, work / "text.asc")
    assert r.returncode != 0 and "verified" not in r.stdout


@needs_gpg
def test_verify_repo_leaves_no_scratch_folder_behind_whether_the_repository_verifies_or_not(work, keys, signed_repo):
    tmp = work / "tmp"
    tmp.mkdir()
    assert verify(signed_repo, keys["a"].asc, env={"TMPDIR": str(tmp)}).returncode == 0
    assert verify(signed_repo, keys["b"].asc, env={"TMPDIR": str(tmp)}).returncode == 1
    assert list(tmp.iterdir()) == []


# ==================================================================================================================
# 4. dev-key.sh and make-signing-key.sh
# ==================================================================================================================

@needs_gpg
def test_dev_key_makes_one_key_in_a_folder_and_prints_the_same_fingerprint_every_time(work):
    d = work / "dev"
    first = run([DEV_KEY, d])
    assert first.returncode == 0, first.stderr
    fpr = first.stdout.strip()
    assert FPR.match(fpr) and first.stdout == fpr + "\n" and first.stderr == ""
    assert sorted(p.name for p in d.iterdir()) == ["fingerprint", "gnupg", "public.asc"]
    assert (d / "fingerprint").read_text() == fpr + "\n" and stat.S_IMODE((d / "gnupg").stat().st_mode) == 0o700
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in (d / "fingerprint", d / "public.asc")}
    second = run([DEV_KEY, d])
    assert second.returncode == 0 and second.stdout == first.stdout
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in before} == before
    # A relative folder is the same folder.
    relative = run([DEV_KEY, d.name], cwd=d.parent)
    assert relative.stdout == first.stdout


@needs_gpg
def test_the_development_key_signs_and_its_public_key_verifies_what_it_signed(work):
    d = work / "dev"
    fpr = run([DEV_KEY, d]).stdout.strip()
    rows = show_keys(d / "public.asc", work)
    assert fingerprints(rows) == [fpr] and [r[0] for r in rows].count("pub") == 1
    pub = next(r for r in rows if r[0] == "pub")
    assert pub[6] == "" and set(pub[11].lower()) >= {"c", "s"}, "a key that does not expire, and certifies and signs"
    assert "development key (not for release)" in next(r for r in rows if r[0] == "uid")[9]
    data = work / "data"
    data.write_text("a package\n")
    gpg(d / "gnupg", "--detach-sign", "--local-user", fpr, "--output", f"{data}.sig", data)
    verifier = make_home(work, "verifier")
    gpg(verifier, "--import", d / "public.asc")
    assert gpg(verifier, "--verify", f"{data}.sig", data, check=False).returncode == 0
    # The public file holds no secret.
    assert b"PRIVATE" not in (d / "public.asc").read_bytes()


@needs_gpg
def test_dev_key_throws_away_what_an_earlier_run_that_stopped_half_way_left_and_starts_again(work):
    d = work / "dev"
    fpr = run([DEV_KEY, d]).stdout.strip()
    (d / "public.asc").unlink()
    again = run([DEV_KEY, d])
    assert again.returncode == 0, again.stderr
    new = again.stdout.strip()
    assert FPR.match(new) and new != fpr
    assert (d / "fingerprint").read_text() == new + "\n"
    assert fingerprints(show_keys(d / "public.asc", work)) == [new]
    # What it holds now is a whole key again: the next call leaves it be.
    assert run([DEV_KEY, d]).stdout.strip() == new


@needs_gpg
def test_dev_key_refuses_a_folder_whose_gnupg_home_would_be_too_long_for_the_agents_socket(work):
    def folder(home_length: int) -> Path:
        fill = home_length - len("/gnupg") - len(str(work)) - 1
        return work / ("d" * fill)
    ok = folder(79)
    assert len(f"{ok}/gnupg") == 79
    r = run([DEV_KEY, ok])
    assert r.returncode == 0 and FPR.match(r.stdout.strip()), r.stderr
    long = folder(80)
    r = run([DEV_KEY, long])
    assert r.returncode == 1 and r.stdout == ""
    assert f"Error: {long}/gnupg is too long for GnuPG's agent socket; pick a shorter DIR" in r.stderr
    assert not (long / "fingerprint").exists() and not (long / "public.asc").exists()


def test_dev_key_needs_a_folder():
    r = run([DEV_KEY])
    assert r.returncode != 0 and "usage: dev-key.sh DIR" in r.stderr and r.stdout == ""


PASSPHRASE = "twelve-chars"   # exactly the shortest the script takes: 12 characters


@pytest.fixture(scope="session")
def made_key(short_root):
    """scripts/release/make-signing-key.sh run once, the way the owner runs it but with the passphrase in the environment
    (so no one has to type), in a folder of its own, with a GnuPG home in the environment that it must leave alone."""
    if _gpg_version() < (2, 2):
        pytest.skip("needs GnuPG 2.2 or newer")
    base = short_root / "made"
    base.mkdir()
    canary = make_home(base, "canary")
    for p in canary.iterdir():
        p.unlink()
    out = base / "key"
    r = run([MAKE_KEY, out], env={"BOMBADIL_KEY_PASSPHRASE": PASSPHRASE, "GNUPGHOME": str(canary), "HOME": str(base)},
            stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    yield {"out": out, "run": r, "canary": canary, "base": base, "fpr": (out / "fingerprint.txt").read_text().strip()}
    stop_agents(base)


@needs_gpg
def test_make_signing_key_writes_four_files_that_only_its_owner_can_read_and_says_what_to_do(made_key):
    out, r = made_key["out"], made_key["run"]
    assert sorted(p.name for p in out.iterdir()) == [
        "bombadil-signing-public.asc", "fingerprint.txt", "github-secret-BOMBADIL_SIGNING_KEY.txt", "master-key-backup.asc.gpg"]
    assert [stat.S_IMODE(p.stat().st_mode) for p in out.iterdir()] == [0o600] * 4
    assert stat.S_IMODE(out.stat().st_mode) == 0o700
    assert FPR.match(made_key["fpr"]) and f"The key's fingerprint is\n  {made_key['fpr']}\n" in r.stdout
    assert re.search(r"The signing subkey works until 20\d\d-\d\d-\d\d\.", r.stdout)
    for step in ("BOMBADIL_SIGNING_KEY", "packaging/bombadil-keyring/signing-key.asc", "master-key-backup.asc.gpg"):
        assert step in r.stdout
    # The passphrase is nowhere: not on the screen, not in a file (the backup is locked with it).
    assert PASSPHRASE not in r.stdout + r.stderr
    assert not [p for p in out.iterdir() if PASSPHRASE.encode() in p.read_bytes()]


@needs_gpg
def test_make_signing_key_leaves_the_gnupg_home_the_caller_had_alone(made_key):
    assert list(made_key["canary"].iterdir()) == []


@needs_gpg
def test_the_public_key_is_a_master_that_can_only_certify_with_a_signing_subkey_that_ends_in_two_years(made_key, work):
    out = made_key["out"]
    public = out / "bombadil-signing-public.asc"
    assert b"PRIVATE" not in public.read_bytes() and public.read_text().startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----")
    rows = show_keys(public, work)
    assert fingerprints(rows) == [made_key["fpr"]]
    pub = next(r for r in rows if r[0] == "pub")
    assert set(pub[11]) - set("ESCAD") == {"c"}, f"the master key's own capabilities are {pub[11]}"   # lowercase: its own
    assert pub[6] == "", "the master key does not expire"
    subs = [r for r in rows if r[0] == "sub"]
    assert len(subs) == 1 and subs[0][11] == "s"
    days = (datetime.fromtimestamp(int(subs[0][6]), UTC) - datetime.now(UTC)).days
    assert 725 <= days <= 731, f"the signing subkey ends in {days} days"


@needs_gpg
def test_the_secret_to_paste_is_one_line_that_makes_a_home_with_a_stub_of_the_master_key_that_signs(made_key, work):
    out, fpr = made_key["out"], made_key["fpr"]
    secret = out / "github-secret-BOMBADIL_SIGNING_KEY.txt"
    text = secret.read_text()
    assert text.endswith("\n") and "\n" not in text[:-1] and re.fullmatch(r"[A-Za-z0-9+/=]+", text.strip())
    # Fed to the importer the way the workflow does (base64 -d), it is a secret key block, and nothing else.
    decoded = run(["base64", "-d", secret]).stdout
    assert decoded.startswith("-----BEGIN PGP PRIVATE KEY BLOCK-----")
    home = make_home(work, "ci")
    gpg(home, "--import", input=decoded)
    rows = colons(gpg(home, "--with-colons", "--list-secret-keys").stdout)
    sec = [r for r in rows if r[0] == "sec"]
    # GnuPG writes "#" in the 15th field when the secret part of the key is a stub: the master key is not here.
    assert len(sec) == 1 and sec[0][14] == "#" and fingerprints(rows) == [fpr]
    assert [r[11] for r in rows if r[0] == "ssb"] == ["s"]
    # It signs, as CI will, and the public key from the repository verifies it.
    data = work / "data"
    data.write_text("a package\n")
    gpg(home, "--detach-sign", "--local-user", fpr, "--output", f"{data}.sig", data)
    verifier = make_home(work, "verifier")
    gpg(verifier, "--import", out / "bombadil-signing-public.asc")
    assert gpg(verifier, "--verify", f"{data}.sig", data, check=False).returncode == 0
    # And what the repository will hold works as a keyring and as the key of a signed repository.
    repo = make_repo(work / "r")
    key = Key(fpr, home, out / "bombadil-signing-public.asc")
    assert verify(sign_repo(repo, key), key.asc).returncode == 0
    assert keyring_files(key.asc, work / "k").stdout == f"{fpr}\n"


@needs_gpg
def test_the_backup_of_the_master_key_opens_with_the_passphrase_and_holds_the_secret_of_the_master_key(made_key, work):
    out, fpr = made_key["out"], made_key["fpr"]
    backup = out / "master-key-backup.asc.gpg"
    opener = make_home(work, "opener")
    right = gpg(opener, "--decrypt", "--passphrase-fd", "0", backup, input=PASSPHRASE + "\n", check=False)
    assert right.returncode == 0 and right.stdout.startswith("-----BEGIN PGP PRIVATE KEY BLOCK-----")
    wrong = gpg(make_home(work, "wrong"), "--decrypt", "--passphrase-fd", "0", backup, input="not the passphrase\n",
                check=False)
    assert wrong.returncode != 0 and "BEGIN PGP" not in wrong.stdout
    home = make_home(work, "restored")
    gpg(home, "--import", input=right.stdout)
    sec = [r for r in colons(gpg(home, "--with-colons", "--list-secret-keys").stdout) if r[0] == "sec"]
    assert len(sec) == 1 and sec[0][14] != "#", "the whole master key is in the backup"
    assert primary_fpr(home, fpr) == fpr


@needs_gpg
def test_make_signing_key_refuses_a_folder_that_exists_and_leaves_it_as_it_was(work):
    out = work / "key"
    out.mkdir()
    (out / "old-key.asc").write_text("an earlier key\n")
    r = run([MAKE_KEY, out], env={"BOMBADIL_KEY_PASSPHRASE": PASSPHRASE}, stdin=subprocess.DEVNULL)
    assert r.returncode == 1
    assert f"Error: {out} already exists. This makes a new key, and an old one is not to be overwritten" in r.stderr
    assert [p.name for p in out.iterdir()] == ["old-key.asc"] and (out / "old-key.asc").read_text() == "an earlier key\n"
    # A file in its place is refused in the same way.
    (work / "afile").write_text("x")
    r = run([MAKE_KEY, work / "afile"], env={"BOMBADIL_KEY_PASSPHRASE": PASSPHRASE}, stdin=subprocess.DEVNULL)
    assert r.returncode == 1


@needs_gpg
def test_make_signing_key_refuses_a_passphrase_under_twelve_characters_and_makes_nothing(work):
    out = work / "key"
    r = run([MAKE_KEY, out], env={"BOMBADIL_KEY_PASSPHRASE": PASSPHRASE[:-1]}, stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "Error: the passphrase is under 12 characters, so nothing was made" in r.stderr
    assert not out.exists()


@needs_gpg
def test_make_signing_key_with_no_passphrase_and_no_terminal_says_it_needs_one(work):
    out = work / "key"
    r = run([MAKE_KEY, out], stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "Error: this asks for a passphrase and needs a terminal" in r.stderr
    assert not out.exists()


@needs_gpg
def test_make_signing_key_takes_the_name_and_the_life_of_the_subkey_from_the_environment(work):
    out = work / "key"
    env = {"BOMBADIL_KEY_PASSPHRASE": PASSPHRASE, "BOMBADIL_KEY_NAME": "Acme test signing", "BOMBADIL_KEY_SUBKEY_LIFE": "30d"}
    r = run([MAKE_KEY, out], env=env, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    rows = show_keys(out / "bombadil-signing-public.asc", work)
    assert next(row for row in rows if row[0] == "uid")[9] == "Acme test signing"
    days = (datetime.fromtimestamp(int(next(row for row in rows if row[0] == "sub")[6]), UTC) - datetime.now(UTC)).days
    assert 28 <= days <= 30
    stop_agents(work)


# ==================================================================================================================
# 5. bombadil-channel on a fake root
# ==================================================================================================================

SOURCE_CHANNEL = ("# Which releases this computer takes. A comment that says stable, and testing.\n"
                  "# Server = https://example.com/commented-out/stable\n"
                  f"Server = {URL}/stable\n"
                  "Server = https://mirror.example.com/bombadil/stable\n")


def channel_root(base: Path, text: str | None = SOURCE_CHANNEL, *, mode: int = 0o644) -> Path:
    root = base / "root"
    (root / "etc/pacman.d").mkdir(parents=True)
    (root / "var/lib/pacman/sync").mkdir(parents=True)
    for name in ("bombadil.db", "bombadil.db.sig", "bombadil.files", "core.db", "core.db.sig"):
        (root / "var/lib/pacman/sync" / name).write_text(f"{name}\n")
    if text is not None:
        channel = root / "etc/pacman.d/bombadil-channel"
        channel.write_text(text)
        channel.chmod(mode)
    return root


def channel(root: Path, *args) -> subprocess.CompletedProcess:
    return run([CHANNEL_CMD, *args], env={"BOMBADIL_ROOT": str(root)})


def synced(root: Path) -> list[str]:
    return sorted(p.name for p in (root / "var/lib/pacman/sync").iterdir())


@pytest.mark.parametrize("server, said", [
    (f"{URL}/stable", "stable"),
    (f"{URL}/testing", "testing"),
    ("http://10.0.2.2:8123/stable", "stable"),
    ("https://mirror.example.com/bombadil", "custom (https://mirror.example.com/bombadil)"),
    (f"{URL}/unstable", f"custom ({URL}/unstable)"),
    (f"{URL}/stable/", f"custom ({URL}/stable/)"),
])
def test_the_channel_command_with_no_argument_says_which_channel_the_first_server_line_names(tmp_path, server, said):
    root = channel_root(tmp_path, f"# Which releases.\nServer = {server}\n")
    r = channel(root)
    assert r.returncode == 0 and r.stdout == said + "\n" and r.stderr == ""


def test_the_channel_command_with_no_argument_says_what_a_file_with_no_server_line_means(tmp_path):
    root = channel_root(tmp_path, "# This build was made with no address to take releases from.\n"
                                  "# Server = https://example.com/x/stable\n")
    r = channel(root)
    assert r.returncode == 0 and r.stdout.startswith("This computer takes no releases from the internet")
    # Whitespace around the line and its equals sign is read the way pacman reads it.
    root = channel_root(tmp_path / "spaces", f"  Server=  {URL}/testing  \n")
    assert channel(root).stdout == "testing\n"


def test_switching_channel_rewrites_the_last_word_of_the_first_server_line_and_nothing_else(tmp_path):
    root = channel_root(tmp_path, mode=0o640)
    before = root / "etc/pacman.d/bombadil-channel"
    r = channel(root, "testing")
    assert r.returncode == 0, r.stderr
    assert before.read_text() == SOURCE_CHANNEL.replace(f"{URL}/stable", f"{URL}/testing", 1)
    # The second Server line, the comment that looks like a server and the comments are as they were.
    assert "Server = https://mirror.example.com/bombadil/stable\n" in before.read_text()
    assert "# Server = https://example.com/commented-out/stable\n" in before.read_text()
    assert stat.S_IMODE(before.stat().st_mode) == 0o640
    assert r.stdout.splitlines()[0] == "This computer now takes the testing channel."
    assert "every merge that has passed its tests" in r.stdout and r.stderr == ""
    assert sorted(p.name for p in before.parent.iterdir()) == ["bombadil-channel"], "no temporary file is left"
    # And back, which is the file as it was.
    r = channel(root, "stable")
    assert r.stdout.splitlines()[0] == "This computer now takes the stable channel." and "the stable build" in r.stdout
    assert before.read_text() == SOURCE_CHANNEL and stat.S_IMODE(before.stat().st_mode) == 0o640


def test_switching_channel_takes_the_synced_bombadil_database_away_so_the_next_sync_reads_the_new_channels(tmp_path):
    root = channel_root(tmp_path)
    assert synced(root) == ["bombadil.db", "bombadil.db.sig", "bombadil.files", "core.db", "core.db.sig"]
    channel(root, "testing")
    # The database of Bombadil's repository and its signature; the other repositories' and the file list stay.
    assert synced(root) == ["bombadil.files", "core.db", "core.db.sig"]
    assert channel(root, "testing").returncode == 0 and synced(root) == ["bombadil.files", "core.db", "core.db.sig"]


def test_a_channel_that_is_already_set_is_said_so_and_changes_nothing(tmp_path):
    root = channel_root(tmp_path)
    file = root / "etc/pacman.d/bombadil-channel"
    stamp = file.stat().st_mtime_ns
    r = channel(root, "stable")
    assert r.returncode == 0 and r.stdout == "This computer already takes the stable channel.\n"
    assert file.read_text() == SOURCE_CHANNEL and file.stat().st_mtime_ns == stamp
    assert len(synced(root)) == 5, "a database that is still the right one stays"
    channel(root, "testing")
    r = channel(root, "testing")
    assert r.stdout == "This computer already takes the testing channel.\n"


@pytest.mark.parametrize("args, code, message", [
    (["nightly"], 2, "bombadil-channel: a channel is stable or testing, not nightly"),
    (["Stable"], 2, "a channel is stable or testing, not Stable"),
    ([""], 2, "a channel is stable or testing, not "),
    (["stable", "testing"], 2, "usage: bombadil-channel [stable|testing]"),
])
def test_an_unknown_channel_or_a_wrong_call_is_refused_and_the_file_is_not_touched(tmp_path, args, code, message):
    root = channel_root(tmp_path)
    file = root / "etc/pacman.d/bombadil-channel"
    r = channel(root, *args)
    assert r.returncode == code and message in r.stderr and r.stdout == ""
    assert file.read_text() == SOURCE_CHANNEL and len(synced(root)) == 5


def test_a_server_that_is_not_one_of_bombadils_channels_is_left_as_it_is_and_says_so(tmp_path):
    custom = "# A mirror a person chose.\nServer = https://mirror.example.com/bombadil\n"
    root = channel_root(tmp_path, custom)
    file = root / "etc/pacman.d/bombadil-channel"
    r = channel(root, "testing")
    assert r.returncode == 1 and r.stdout == ""
    assert (f"bombadil-channel: the server in {file} (https://mirror.example.com/bombadil) is not one of Bombadil's channels, "
            "so it is left as it is") in r.stderr
    assert file.read_text() == custom and len(synced(root)) == 5
    # Asking for the channel it already would be is not an excuse to change it either.
    assert channel(root, "stable").returncode == 1


def test_a_file_with_no_server_line_cannot_be_switched_and_says_the_build_had_no_address(tmp_path):
    root = channel_root(tmp_path, "# This build was made with no address to take releases from.\n")
    r = channel(root, "testing")
    assert r.returncode == 1 and "names no server, because this build was made with no address for releases" in r.stderr
    assert len(synced(root)) == 5


def test_with_no_channel_file_the_command_says_so_and_does_not_make_one(tmp_path):
    root = channel_root(tmp_path, None)
    for args in ([], ["testing"], ["nightly"]):
        r = channel(root, *args)
        assert r.returncode == 1 and r.stdout == ""
        assert (f"bombadil-channel: there is no {root}/etc/pacman.d/bombadil-channel; "
                "is the bombadil package installed?") in r.stderr
    assert not (root / "etc/pacman.d/bombadil-channel").exists()


def test_the_root_prefix_may_end_in_a_slash(tmp_path):
    root = channel_root(tmp_path)
    r = run([CHANNEL_CMD, "testing"], env={"BOMBADIL_ROOT": f"{root}/"})
    assert r.returncode == 0 and f"{URL}/testing" in (root / "etc/pacman.d/bombadil-channel").read_text()


# ==================================================================================================================
# 6. bombadil-keyring: the scriptlet and the PKGBUILD
# ==================================================================================================================

def keyring_world(base: Path, *, pacman_key: bool = True) -> tuple[Path, Path]:
    """A fake root with a pacman-key that logs what it is asked and answers by the environment: PK_NO_KEYRING makes
    --list-keys fail (the computer has no keyring yet), PK_FAIL_POPULATE makes --populate fail."""
    root = base / "root"
    (root / "usr/bin").mkdir(parents=True)
    log = base / "pacman-key.log"
    if pacman_key:
        fake = root / "usr/bin/pacman-key"
        fake.write_text('#!/bin/sh\necho "$*" >> "$PK_LOG"\n'
                        'case "$1" in\n'
                        '  --list-keys) [ -z "$PK_NO_KEYRING" ] ;;\n'
                        '  --populate) [ -z "$PK_FAIL_POPULATE" ] ;;\n'
                        'esac\n')
        fake.chmod(0o755)
    return root, log


def keyring_scriptlet(function: str, root: Path, log: Path, **env) -> subprocess.CompletedProcess:
    # Under set -e, which pacman may run it with: a function that fails stops the shell before "rc" is printed.
    return bash('set -euo pipefail; source "$1"; "$2"; echo "rc=$?"', KEYRING_INSTALL, function,
                env={"BOMBADIL_ROOT": str(root), "PK_LOG": str(log), **env})


def pk_calls(log: Path) -> list[str]:
    return log.read_text().splitlines() if log.exists() else []


@pytest.mark.parametrize("function", ["post_install", "post_upgrade"])
def test_the_keyring_scriptlet_loads_the_bombadil_keyring_when_pacman_has_a_keyring(tmp_path, function):
    root, log = keyring_world(tmp_path)
    r = keyring_scriptlet(function, root, log)
    assert r.stdout == "rc=0\n" and r.stderr == ""
    assert pk_calls(log) == ["--list-keys", "--populate bombadil"]


@pytest.mark.parametrize("function", ["post_install", "post_upgrade"])
def test_the_keyring_scriptlet_loads_nothing_where_pacmans_keyring_does_not_exist_yet(tmp_path, function):
    root, log = keyring_world(tmp_path)
    r = keyring_scriptlet(function, root, log, PK_NO_KEYRING="1")
    assert r.stdout == "rc=0\n" and r.stderr == ""
    assert pk_calls(log) == ["--list-keys"], "populate runs only when the keyring can be listed"


@pytest.mark.parametrize("function", ["post_install", "post_upgrade"])
def test_the_keyring_scriptlet_never_fails_the_transaction_and_says_what_mends_a_failed_load(tmp_path, function):
    root, log = keyring_world(tmp_path)
    r = keyring_scriptlet(function, root, log, PK_FAIL_POPULATE="1")
    assert r.stdout == "rc=0\n"
    assert r.stderr == "bombadil-keyring: the keys were not loaded; run: sudo pacman-key --populate bombadil\n"
    assert pk_calls(log) == ["--list-keys", "--populate bombadil"]
    # No pacman-key at all (a root that is not a system) is no failure either.
    root, log = keyring_world(tmp_path / "bare", pacman_key=False)
    assert keyring_scriptlet(function, root, log).stdout == "rc=0\n" and pk_calls(log) == []


def test_the_keyring_scriptlet_uses_the_pacman_key_of_the_root_and_not_the_one_on_the_path(tmp_path):
    root, log = keyring_world(tmp_path)
    other = tmp_path / "bin"
    other.mkdir()
    (other / "pacman-key").write_text(f'#!/bin/sh\necho "the one on the path" >> "{tmp_path}/path.log"\n')
    (other / "pacman-key").chmod(0o755)
    r = keyring_scriptlet("post_upgrade", root, log, PATH=f"{other}:{TOOLS}")
    assert r.stdout == "rc=0\n" and not (tmp_path / "path.log").exists() and pk_calls(log)


def keyring_stage(base: Path) -> Path:
    stage = base / "kstage"
    stage.mkdir(parents=True)
    for i, name in enumerate(KEYRING_FILES):
        (stage / name).write_bytes(f"{name} {i}\n".encode())
    return stage


def run_keyring_package(base: Path, stage: Path, *, umask: str = "022",
                        stage_var: bool = True) -> tuple[subprocess.CompletedProcess, Path]:
    pkgdir = base / "pkgdir"
    pkgdir.mkdir(exist_ok=True)
    # makepkg runs package() under set -e: a command that fails in it ends the build.
    script = f'set -e; umask {umask}; pkgdir="$1"; {"BOMBADIL_KEYRING_STAGE=$2;" if stage_var else ""} source "$3"; package'
    r = bash(script, pkgdir, stage, KEYRING_PKGBUILD, env={"BOMBADIL_KEYRING_PKGVER": "20261201"})
    return r, pkgdir


@pytest.mark.parametrize("umask, stage_mode", [("022", 0o644), ("077", 0o600)])
def test_the_keyring_package_installs_its_three_files_at_usr_share_pacman_keyrings_with_mode_644(tmp_path, umask, stage_mode):
    stage = keyring_stage(tmp_path)
    for p in stage.iterdir():
        p.chmod(stage_mode)     # a checkout made under a restrictive umask must not make an unreadable package
    r, pkgdir = run_keyring_package(tmp_path, stage, umask=umask)
    assert r.returncode == 0, r.stderr
    keyrings = pkgdir / "usr/share/pacman/keyrings"
    assert sorted(str(p.relative_to(pkgdir)) for p in pkgdir.rglob("*")) == sorted([
        "usr", "usr/share", "usr/share/pacman", "usr/share/pacman/keyrings",
        *(f"usr/share/pacman/keyrings/{n}" for n in KEYRING_FILES)])
    for name in KEYRING_FILES:
        assert (keyrings / name).read_bytes() == (stage / name).read_bytes()
        assert stat.S_IMODE((keyrings / name).stat().st_mode) == 0o644, name
    modes = {p.relative_to(pkgdir).as_posix(): stat.S_IMODE(p.stat().st_mode) for p in pkgdir.rglob("*") if p.is_dir()}
    assert set(modes.values()) == {0o755}, modes


def test_the_keyring_package_stops_where_the_build_did_not_give_it_the_three_files(tmp_path):
    r, _ = run_keyring_package(tmp_path / "a", keyring_stage(tmp_path / "a"), stage_var=False)
    assert r.returncode != 0 and "BOMBADIL_KEYRING_STAGE is set by scripts/build-package.sh" in r.stderr
    for missing in KEYRING_FILES:
        base = tmp_path / missing
        base.mkdir()
        stage = keyring_stage(base)
        (stage / missing).unlink()
        r, _ = run_keyring_package(base, stage)
        assert r.returncode != 0, f"a package with no {missing} was made"


def test_the_keyring_pkgbuild_says_what_the_package_is_and_names_a_scriptlet_that_is_there():
    r = bash('source "$1"; printf "%s\\n" "$pkgname" "$pkgver" "$pkgrel" "${arch[*]}" "${license[*]}" "$install" '
             '"${#source[@]}" "${options[*]}"', KEYRING_PKGBUILD, env={"BOMBADIL_KEYRING_PKGVER": "20261201"})
    assert r.returncode == 0, r.stderr
    name, ver, rel, arch, licence, install, sources, options = r.stdout.split("\n")[:8]
    assert (name, ver, rel, arch, licence, install, sources) == (
        "bombadil-keyring", "20261201", "1", "any", "MIT", "bombadil-keyring.install", "0")
    assert options == "!strip !debug !docs !emptydirs" and (KEYRING / install).is_file()
    # It cannot be built without the version the build gives it.
    r = bash('source "$1"', KEYRING_PKGBUILD)
    assert r.returncode != 0 and "BOMBADIL_KEYRING_PKGVER is set by scripts/build-package.sh" in r.stderr


def test_the_bombadil_package_depends_on_the_keyring_and_the_image_lists_it():
    r = bash('source "$1"; printf "%s\\n" "${depends[@]}"', BOMBADIL_PKGBUILD, env={"BOMBADIL_PKGVER": "1"})
    depends = r.stdout.split()
    assert "bombadil-keyring" in depends
    lines = (ROOT / "iso/packages.x86_64").read_text().splitlines()
    packages = [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]
    assert "bombadil" in packages and "bombadil-keyring" in packages


@needs_gpg
def test_the_files_keyring_files_makes_are_the_files_the_keyring_package_installs(work, keys):
    assert keyring_files(keys["a"].asc, work / "stage").returncode == 0
    r, pkgdir = run_keyring_package(work, work / "stage")
    assert r.returncode == 0, r.stderr
    installed = pkgdir / "usr/share/pacman/keyrings"
    assert sorted(p.name for p in installed.iterdir()) == sorted(KEYRING_FILES)
    assert (installed / "bombadil-trusted").read_text() == f"{keys['a'].fpr}:4:\n"


# ==================================================================================================================
# 7. build-iso.sh: verify_signing reads the image tree back
# ==================================================================================================================

def function_of(path: Path, name: str) -> str:
    text = path.read_text()
    start = text.index(f"{name}() {{")
    return text[start:text.index("\n}\n", start) + 3]


def verify_signing(work: Path, root: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    """build-iso.sh's own verify_signing (and the function it calls), run under its own set -e against a tree the test made."""
    functions = function_of(BUILD_ISO, "fingerprints_of") + function_of(BUILD_ISO, "verify_signing")
    return bash(f'set -euo pipefail\nwork="$1"\nroot="$2"\n{functions}\nverify_signing', work, root, env=env)


@pytest.fixture(scope="session")
def image_parts(short_root, keys, signed_repo):
    """What the package and the build put in an image, made by the real code: the keyring files of key a, of key b and of
    both, and the repository file and the channel file of a build with an address for releases and one without."""
    base = short_root / "parts"
    base.mkdir()
    parts = {}
    both = base / "both.asc"
    both.write_text(keys["a"].asc.read_text() + keys["b"].asc.read_text())
    for name, asc in (("a", keys["a"].asc), ("b", keys["b"].asc), ("ab", both)):
        r = keyring_files(asc, base / f"keyring-{name}")
        assert r.returncode == 0, r.stderr
        parts[f"keyring-{name}"] = base / f"keyring-{name}"
    for name, env in (("none", {}), ("url", {"BOMBADIL_RELEASES_URL": URL})):
        r = stage(base / f"stage-{name}", env)
        assert r.returncode == 0, r.stderr
        parts[f"stage-{name}"] = base / f"stage-{name}/etc/pacman.d"
    parts["both.asc"] = both
    parts["repo-a"] = signed_repo
    parts["repo-b"] = sign_repo(make_repo(base / "repo-b"), keys["b"])
    return parts


def make_image(work: Path, parts: dict, keys: dict, *, channel: str = "none", keyring: str = "a", sign: str = "a",
               build_asc: Path | None = None) -> Path:
    """A tree as mkarchiso leaves it (keyring: whose keyring package it holds; sign: whose signature its copy of the repository
    has), with the build's record of what signed it and which key file it made the keyring from ($work/signing.env)."""
    rootfs = work / "build/x86_64/airootfs"
    etc = rootfs / "etc/pacman.d"
    etc.mkdir(parents=True)
    shutil.copy(parts[f"stage-{channel}"] / "bombadil.conf", etc)
    shutil.copy(parts[f"stage-{channel}"] / "bombadil-channel", etc)
    shutil.copytree(parts[f"keyring-{keyring}"], rootfs / "usr/share/pacman/keyrings")
    copy_repo(parts[f"repo-{sign}"], rootfs / "var/lib/bombadil/repo")
    asc = build_asc or {"a": keys["a"].asc, "b": keys["b"].asc, "ab": parts["both.asc"]}[keyring]
    # build-package.sh writes this with printf %q, so a path with a space in it arrives escaped.
    r = bash('printf "sign_key=%q\\nkeyring_asc=%q\\n" "$1" "$2" > "$3"', keys[sign].fpr, asc, work / "signing.env")
    assert r.returncode == 0, r.stderr
    return rootfs


def release_root(base: Path, asc: Path) -> Path:
    """The repository root of a release build, as verify_signing finds the key it must trust."""
    root = base / "rel"
    (root / "scripts/release").mkdir(parents=True)
    shutil.copy2(VERIFY_REPO, root / "scripts/release/verify-repo.sh")
    (root / "packaging/bombadil-keyring").mkdir(parents=True)
    shutil.copy2(asc, root / "packaging/bombadil-keyring/signing-key.asc")
    return root


def plain_root(base: Path) -> Path:
    root = base / "plain"
    (root / "scripts/release").mkdir(parents=True)
    shutil.copy2(VERIFY_REPO, root / "scripts/release/verify-repo.sh")
    return root


RELEASE_ENV = {"BOMBADIL_RELEASE": "1", "BOMBADIL_RELEASES_URL": URL}


@needs_gpg
def test_an_image_that_trusts_the_key_it_was_signed_with_and_requires_it_passes(work, keys, image_parts):
    make_image(work, image_parts, keys)
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 0, r.stderr
    assert r.stdout == (f"The image trusts {keys['a'].fpr} and requires it on every update, "
                        "and holds a signed copy of the repository.\n")
    # A test build given an address for releases may name it in the channel too.
    make_image(work / "u", image_parts, keys, channel="url")
    r = verify_signing(work / "u", plain_root(work / "u"), {"BOMBADIL_RELEASES_URL": URL})
    assert r.returncode == 0, r.stderr


@needs_gpg
def test_an_image_with_a_replacement_key_beside_the_old_one_passes_when_the_build_file_holds_both(work, keys, image_parts):
    make_image(work, image_parts, keys, keyring="ab")
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 0, r.stderr
    trusted = r.stdout.removeprefix("The image trusts ").split(" and requires")[0].split()
    assert sorted(trusted) == sorted([keys["a"].fpr, keys["b"].fpr])


@needs_gpg
def test_a_signing_record_with_a_path_that_has_a_space_in_it_is_read_back(work, keys, image_parts):
    spaced = work / "a folder"
    spaced.mkdir()
    shutil.copy(keys["a"].asc, spaced / "public key.asc")
    make_image(work, image_parts, keys, build_asc=spaced / "public key.asc")
    assert "public\\ key.asc" in (work / "signing.env").read_text()
    assert verify_signing(work, plain_root(work)).returncode == 0


@needs_gpg
@pytest.mark.parametrize("name", KEYRING_FILES)
def test_an_image_with_a_keyring_file_missing_is_refused_naming_the_file(work, keys, image_parts, name):
    rootfs = make_image(work, image_parts, keys)
    (rootfs / "usr/share/pacman/keyrings" / name).unlink()
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1
    assert (f"Error: the image has no /usr/share/pacman/keyrings/{name}, "
            "so it would trust no signature of Bombadil's") in r.stderr


@needs_gpg
def test_an_image_whose_keyring_holds_another_key_than_the_builds_is_refused_with_both_named(work, keys, image_parts):
    make_image(work, image_parts, keys, keyring="b", sign="a", build_asc=keys["a"].asc)
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1
    assert (f"Error: the keyring in the image holds {keys['b'].fpr}, "
            f"and this build's keyring file holds {keys['a'].fpr}") in r.stderr
    # A keyring that holds one more key than the build's file is not the build's keyring either.
    make_image(work / "x", image_parts, keys, keyring="ab", build_asc=keys["a"].asc)
    r = verify_signing(work / "x", plain_root(work / "x"))
    assert r.returncode == 1 and "the keyring in the image holds" in r.stderr


@needs_gpg
def test_an_image_with_no_key_in_its_keyring_file_is_refused(work, keys, image_parts):
    rootfs = make_image(work, image_parts, keys)
    (rootfs / "usr/share/pacman/keyrings/bombadil.gpg").write_bytes(b"")
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1
    assert f"Error: the keyring in the image holds no key, and this build's keyring file holds {keys['a'].fpr}" in r.stderr


@needs_gpg
def test_an_image_whose_build_file_holds_no_key_is_refused(work, keys, image_parts):
    (work / "none.asc").write_text("")
    make_image(work, image_parts, keys, build_asc=work / "none.asc")
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1 and f"Error: could not read a key from {work / 'none.asc'}" in r.stderr


@needs_gpg
@pytest.mark.parametrize("trusted", ["other", "extra", "none"])
def test_an_image_that_trusts_other_keys_than_the_ones_in_its_keyring_is_refused(work, keys, image_parts, trusted):
    rootfs = make_image(work, image_parts, keys)
    file = rootfs / "usr/share/pacman/keyrings/bombadil-trusted"
    other = f"{keys['b'].fpr}:4:\n"
    file.write_text({"other": other, "extra": file.read_text() + other, "none": ""}[trusted])
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1 and "Error: the image trusts other keys than the ones in its keyring" in r.stderr


@needs_gpg
def test_an_image_built_with_a_key_that_its_keyring_does_not_hold_is_refused(work, keys, image_parts):
    # The build says key b signed it, and the keyring (and the file it was made from) hold key a.
    make_image(work, image_parts, keys, sign="b")
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1 and f"Error: the image does not hold the key {keys['b'].fpr} that signed this build" in r.stderr


@needs_gpg
@pytest.mark.parametrize("line", [
    "SigLevel = Optional TrustAll",
    "SigLevel = Optional",
    "SigLevel = Required",
    "SigLevel = DatabaseRequired",
    "SigLevel = Never",
    "# SigLevel = Required DatabaseRequired",
    "SigLevel = Required DatabaseRequired TrustAll",
    None,
])
def test_an_image_whose_repository_file_does_not_require_a_signature_on_packages_and_database_is_refused(
        work, keys, image_parts, line):
    rootfs = make_image(work, image_parts, keys)
    conf = rootfs / "etc/pacman.d/bombadil.conf"
    lines = conf.read_text().splitlines()
    index = lines.index("SigLevel = Required DatabaseRequired")
    if line is None:
        del lines[index]
    else:
        lines[index] = line
    conf.write_text("\n".join(lines) + "\n")
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1
    assert "Error: /etc/pacman.d/bombadil.conf in the image does not require a signature on packages and database" in r.stderr


@needs_gpg
def test_an_image_whose_repository_file_does_not_include_the_channel_is_refused(work, keys, image_parts):
    rootfs = make_image(work, image_parts, keys)
    conf = rootfs / "etc/pacman.d/bombadil.conf"
    include = "Include = /etc/pacman.d/bombadil-channel"
    conf.write_text(conf.read_text().replace(include, "# " + include))
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1 and "Error: /etc/pacman.d/bombadil.conf in the image does not include the channel file" in r.stderr


@needs_gpg
def test_an_image_with_no_channel_file_is_refused(work, keys, image_parts):
    rootfs = make_image(work, image_parts, keys)
    (rootfs / "etc/pacman.d/bombadil-channel").unlink()
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1 and "Error: the image has no /etc/pacman.d/bombadil-channel" in r.stderr


@needs_gpg
def test_an_image_of_a_build_with_no_address_for_releases_that_names_a_server_is_refused(work, keys, image_parts):
    make_image(work, image_parts, keys, channel="url")
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1
    assert "Error: the channel file in the image names a server, and this build was given no address for releases" in r.stderr


@needs_gpg
def test_a_release_image_that_names_the_stable_channel_of_the_address_and_trusts_the_repository_key_passes(
        work, keys, image_parts):
    make_image(work, image_parts, keys, channel="url")
    r = verify_signing(work, release_root(work, keys["a"].asc), RELEASE_ENV)
    assert r.returncode == 0, r.stderr
    assert f"The image trusts {keys['a'].fpr} and requires it" in r.stdout


@needs_gpg
@pytest.mark.parametrize("what", ["no server", "testing", "another address", "http", "another place's stable"])
def test_a_release_image_whose_channel_does_not_name_the_https_stable_channel_of_the_address_is_refused(
        work, keys, image_parts, what):
    rootfs = make_image(work, image_parts, keys, channel="url")
    channel = rootfs / "etc/pacman.d/bombadil-channel"
    server = f"Server = {URL}/stable"
    replacement = {"no server": "# " + server, "testing": f"Server = {URL}/testing",
                   "another address": "Server = https://mirror.example.com/x/stable",
                   "http": f"Server = {URL.replace('https', 'http')}/stable",
                   "another place's stable": f"Server = {URL}/stable/extra"}[what]
    channel.write_text(channel.read_text().replace(server, replacement))
    r = verify_signing(work, release_root(work, keys["a"].asc), RELEASE_ENV)
    assert r.returncode == 1
    assert f"Error: the channel file in the image does not name {URL}/stable" in r.stderr


@needs_gpg
def test_a_release_image_that_was_built_with_no_address_names_no_server_and_is_refused(work, keys, image_parts):
    make_image(work, image_parts, keys, channel="none")
    r = verify_signing(work, release_root(work, keys["a"].asc), RELEASE_ENV)
    assert r.returncode == 1 and f"does not name {URL}/stable" in r.stderr


@needs_gpg
def test_a_release_image_that_trusts_another_key_than_the_one_in_the_repository_is_refused(work, keys, image_parts):
    make_image(work, image_parts, keys, channel="url", keyring="b", sign="b")
    r = verify_signing(work, release_root(work, keys["a"].asc), RELEASE_ENV)
    assert r.returncode == 1
    assert "Error: a release must trust packaging/bombadil-keyring/signing-key.asc and no other key" in r.stderr
    # The development key a test build made is the very thing a release must not hold: the same image passes
    # as a test build, and the release check is the one that refuses it.
    make_image(work / "t", image_parts, keys, keyring="b", sign="b")
    assert verify_signing(work / "t", plain_root(work / "t")).returncode == 0


@needs_gpg
@pytest.mark.parametrize("env", [{}, RELEASE_ENV])
def test_an_image_with_a_copy_of_the_repository_that_does_not_verify_is_refused(work, keys, image_parts, env):
    rootfs = make_image(work, image_parts, keys, channel="url" if env else "none")
    flip(rootfs / "var/lib/bombadil/repo" / REPO_FILES[0], 100)
    root = release_root(work, keys["a"].asc) if env else plain_root(work)
    r = verify_signing(work, root, env)
    assert r.returncode == 1
    assert "Error: the copy of the repository on the image does not verify against its own key" in r.stderr


@needs_gpg
@pytest.mark.parametrize("damage", ["unsigned", "other key", "no database link", "no copy"])
def test_an_image_whose_copy_of_the_repository_is_unsigned_signed_by_another_key_or_not_whole_is_refused(
        work, keys, image_parts, damage):
    rootfs = make_image(work, image_parts, keys)
    repo = rootfs / "var/lib/bombadil/repo"
    if damage == "unsigned":
        (repo / f"{REPO_FILES[2]}.sig").unlink()
    elif damage == "other key":
        sign_file(keys["b"], repo / REPO_FILES[1])
    elif damage == "no database link":
        (repo / "bombadil.db").unlink()
    else:
        shutil.rmtree(repo)
    r = verify_signing(work, plain_root(work))
    assert r.returncode == 1
    assert "Error: the copy of the repository on the image does not verify against its own key" in r.stderr


# ==================================================================================================================
# 8. facts about the files
# ==================================================================================================================

def keyring_problems(folder: Path) -> list[str]:
    """What is wrong with a folder that holds the keyring's signing-key.asc, VERSION and revoked list (nothing, if all is
    right)."""
    asc, version, revoked = folder / "signing-key.asc", folder / "VERSION", folder / "revoked"
    problems = []
    if not version.is_file():
        return ["VERSION is not there"]
    lines = version.read_text().splitlines()
    fields = dict(ln.split("=", 1) for ln in lines if "=" in ln)
    if len(lines) != 2 or set(fields) != {"version", "sha256"}:
        problems.append(f"VERSION is not the two lines version= and sha256=: {lines}")
    day = fields.get("version", "")
    try:
        assert re.fullmatch(r"\d{8}", day)
        datetime(int(day[:4]), int(day[4:6]), int(day[6:]), tzinfo=UTC)
    except (ValueError, AssertionError):
        problems.append(f"the version is not a day, YYYYMMDD: {day}")
    if fields.get("sha256") != sha_of(asc, revoked):
        problems.append(f"the sha256 of signing-key.asc and revoked, in that order, is {sha_of(asc, revoked)}, "
                        f"and VERSION says {fields.get('sha256')}")
    text = asc.read_text()
    if not text.startswith("-----BEGIN PGP PUBLIC KEY BLOCK-----") or "PRIVATE" in text:
        problems.append("signing-key.asc is not a public key block")
    problems += revoked_problems(revoked)
    return problems


def revoked_problems(path: Path) -> list[str]:
    lines = path.read_bytes().decode().split("\n")   # (not read_text or splitlines: a carriage return is a line end to those)
    return [f"line {i}: {ln!r} is not a comment, a blank line or a 40-digit fingerprint"
            for i, ln in enumerate(lines, 1)
            if ln and not ln.startswith("#") and not re.fullmatch(r"[0-9A-Fa-f]{40}", ln)]


def keyring_key_problems(folder: Path, scratch: Path) -> list[str]:
    """What is wrong with the key in signing-key.asc itself (needs GnuPG): it is the release key and can be a keyring."""
    asc = folder / "signing-key.asc"
    problems = []
    rows = show_keys(asc, scratch)
    if [r[0] for r in rows].count("sec") or not fingerprints(rows):
        problems.append("signing-key.asc holds no public key, or holds a secret one")
    if any("development key" in r[9] for r in rows if r[0] == "uid"):
        problems.append("signing-key.asc is a development key")
    if not any(r[0] == "sub" and "s" in r[11] and r[1] not in "er" for r in rows):
        problems.append("signing-key.asc has no signing subkey that is valid now")
    r = keyring_files(asc, scratch / "files", env={"BOMBADIL_KEYRING_REVOKED": str(folder / "revoked")})
    if r.returncode != 0:
        problems.append(f"keyring_files refuses it: {r.stderr.strip()}")
    return problems


def test_the_keyring_version_file_goes_with_the_key_and_the_revoked_list_it_was_made_from(work):
    asc = KEYRING / "signing-key.asc"
    if not asc.exists():
        pytest.skip("packaging/bombadil-keyring/signing-key.asc is not in the repository yet: the owner adds it, with "
                    "VERSION, after running scripts/release/make-signing-key.sh")
    assert keyring_problems(KEYRING) == []
    if _gpg_version() >= (2, 2):
        assert keyring_key_problems(KEYRING, work) == []


@needs_gpg
def test_the_checks_on_the_keyring_folder_accept_a_good_one_and_name_what_is_wrong_with_a_bad_one(work, keys, tmp_path):
    def folder(name: str, asc: Path, *, version: str | None = None) -> Path:
        d = tmp_path / name
        d.mkdir()
        shutil.copy(asc, d / "signing-key.asc")
        shutil.copy(KEYRING / "revoked", d / "revoked")
        digest = sha_of(d / "signing-key.asc", d / "revoked")
        (d / "VERSION").write_text(version if version is not None else f"version=20261201\nsha256={digest}\n")
        return d
    split = keys["split"].asc
    good = folder("good", split)
    assert keyring_problems(good) == [] and keyring_key_problems(good, work) == []
    # The digest does not follow a changed key, a changed list, or the order of the two.
    stale = folder("stale", split, version=f"version=20261201\nsha256={'0' * 64}\n")
    assert len(keyring_problems(stale)) == 1 and "sha256" in keyring_problems(stale)[0]
    with (good / "revoked").open("a") as f:
        f.write("0123456789ABCDEF0123456789ABCDEF01234567\n")
    assert "sha256" in keyring_problems(good)[0]
    swapped = folder("swapped", split)
    swapped_digest = hashlib.sha256((swapped / "revoked").read_bytes() + (swapped / "signing-key.asc").read_bytes()).hexdigest()
    (swapped / "VERSION").write_text(f"version=20261201\nsha256={swapped_digest}\n")
    assert "sha256" in keyring_problems(swapped)[0]
    # The version is a day, in two lines, and there is a file.
    digest = sha_of(split, KEYRING / "revoked")
    bad_versions = (f"version=2026-12-01\nsha256={digest}\n", f"version=20261301\nsha256={digest}\n",
                    f"version=1\nsha256={digest}\n", f"sha256={digest}\n", f"version=20261201\nsha256={digest}\nmore=1\n",
                    f"version=20261201\nsha256={digest.upper()}\n", f"version=20261201\nsha256={digest[:-1]}\n")
    for n, text in enumerate(bad_versions):
        assert keyring_problems(folder(f"v{n}", split, version=text)) != [], text
    assert keyring_problems(tmp_path / "nothing") == ["VERSION is not there"]
    # The key is a public key of the release: not a secret one, not a development key, not one that cannot sign.
    secret = work / "secret.asc"
    secret.write_text(gpg(keys["split"].home, "--armor", "--export-secret-subkeys", keys["split"].fpr).stdout)
    assert any("not a public key" in p for p in keyring_problems(folder("secret", secret)))
    assert any("holds no public key, or holds a secret one" in p for p in keyring_key_problems(folder("secret2", secret), work))
    assert any("development key" in p for p in keyring_key_problems(folder("dev", keys["a"].asc), work))
    for name in ("expired", "subexpired"):
        problems = keyring_key_problems(folder(name, keys[name].asc), work)
        assert any("no signing subkey that is valid now" in p or "holds no key that can sign" in p for p in problems), name


def test_the_revoked_list_holds_only_comments_blank_lines_and_whole_fingerprints():
    assert revoked_problems(KEYRING / "revoked") == []
    text = (KEYRING / "revoked").read_text()
    assert text.startswith("#") and text.endswith("\n"), "a comment first says what the file is"
    # (a fingerprint with a space or a carriage return after it would be dropped, and its key still trusted)
    assert "\r" not in text and not re.search(r"[ \t]$", text, re.MULTILINE)


def test_the_check_of_the_revoked_list_names_a_line_that_would_be_dropped_in_silence(tmp_path):
    f = tmp_path / "revoked"
    good = "0123456789ABCDEF0123456789ABCDEF01234567"
    f.write_text(f"# a comment\n\n{good}\n")
    assert revoked_problems(f) == []
    f.write_text(f"{good.lower()}\n")      # keyring_files takes either case
    assert revoked_problems(f) == []
    groups = " ".join(good[i:i + 4] for i in range(0, 40, 4))     # the way gpg prints a fingerprint
    for bad in (good + " ", " " + good, good[:-1], good + "0", good + "\r", groups, good + " # leaked", good[:-1] + "G"):
        f.write_text(f"{good}\n{bad}\n")
        assert len(revoked_problems(f)) == 1 and revoked_problems(f)[0].startswith("line 2"), repr(bad)


# Every script of the release work: the ones named, and whatever else is in scripts/release and tests/repo.
RELEASE_SCRIPTS = [BUILD_PACKAGE, BUILD_ISO, CHANNEL_CMD, *sorted(RELEASE_DIR.glob("*.sh")),
                   *sorted((ROOT / "tests/repo").glob("*.sh"))]


def test_the_release_scripts_are_executable_in_git_and_parse():
    assert [s.relative_to(ROOT).as_posix() for s in RELEASE_SCRIPTS if not s.is_file()] == []
    for script in [*RELEASE_SCRIPTS, KEYRING_INSTALL]:
        r = run(["bash", "-n", script])
        assert r.returncode == 0, f"{script.relative_to(ROOT)}: {r.stderr}"
    assert [s.relative_to(ROOT).as_posix() for s in RELEASE_SCRIPTS if git_mode(s) != "100755"] == []
    assert {DEV_KEY, MAKE_KEY, VERIFY_REPO} <= set(RELEASE_SCRIPTS)
    for script in (CHANNEL_CMD, *RELEASE_DIR.glob("*.sh")):
        text = script.read_text()
        assert text.startswith("#!/usr/bin/env bash\n") and "set -euo pipefail" in text, script.name


@needs_shellcheck
def test_the_release_scripts_and_the_keyring_scriptlet_pass_shellcheck():
    # (tests/repo/e2e.sh is left out: it is the container test's own, and has findings of its own)
    scripts = [s for s in RELEASE_SCRIPTS if s.name != "e2e.sh"]
    r = run([SHELLCHECK, "-x", *scripts, KEYRING_INSTALL])
    assert r.returncode == 0, r.stdout + r.stderr


# -- scripts/release/export-signing-secret.sh: the secret made again from the master key's backup -----------------------

EXPORT = RELEASE_DIR / "export-signing-secret.sh"


def export_env(made_key, **extra) -> dict:
    return {"BOMBADIL_KEYRING_ASC": str(made_key["out"] / "bombadil-signing-public.asc"),
            "BOMBADIL_KEY_PASSPHRASE": PASSPHRASE, **extra}


def secret_listing(work: Path, name: str, value: str) -> tuple:
    """What a secret holds: its primary key (fingerprint and whether the secret part is missing) and its secret subkeys."""
    import base64
    home = make_home(work, f"list-{name}")
    gpg(home, "--import", input=base64.b64decode(value.strip()).decode())
    rows = colons(gpg(home, "--with-colons", "--list-secret-keys").stdout)
    primary = [(r2[0], r2[14]) for r2 in rows if r2[0] == "sec"]
    fprs = [r2[9] for r2 in rows if r2[0] == "fpr"]
    subs = [r2 for r2 in rows if r2[0] == "ssb"]
    stop_agents(home)
    return primary[0], tuple(fprs), len(subs)


def fake_program(folder: Path, name: str, record: Path) -> None:
    """A program that writes what it was given (its arguments, then its input) to a file, and says nothing."""
    folder.mkdir(exist_ok=True)
    f = folder / name
    f.write_text(f'#!/bin/sh\necho "$*" > "{record}.args"\ncat > "{record}"\n')
    f.chmod(0o755)


@needs_gpg
def test_the_export_makes_the_secret_make_signing_key_wrote_and_prints_none_of_it(made_key, work):
    backup = made_key["out"] / "master-key-backup.asc.gpg"
    original = (made_key["out"] / "github-secret-BOMBADIL_SIGNING_KEY.txt").read_text()
    dest = work / "secret.txt"
    r = run([EXPORT, backup, "--file", dest], env=export_env(made_key), stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    # The same key as the maker wrote (GnuPG may order the packets of a key it has read again otherwise, so the bytes are not
    # compared): the master key's secret part is not in it, and the signing subkey is.
    assert secret_listing(work, "made", original) == secret_listing(work, "again", dest.read_text())
    assert secret_listing(work, "made2", original)[0][1] == "#" and secret_listing(work, "made3", original)[1]
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    assert original.strip() not in r.stdout + r.stderr
    # It ran the check the workflows run, and says so.
    assert "signs, and the repository's key verifies it" in r.stderr
    # A file that is there is not overwritten.
    r = run([EXPORT, backup, "--file", dest], env=export_env(made_key), stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "exists already" in r.stderr and dest.read_text() == original


@needs_gpg
def test_the_export_puts_the_secret_on_the_clipboard_or_into_the_environments_secret_and_nowhere_else(made_key, work):
    backup = made_key["out"] / "master-key-backup.asc.gpg"
    original = (made_key["out"] / "github-secret-BOMBADIL_SIGNING_KEY.txt").read_text().strip()
    fakes = work / "fakes"
    clip, gh = work / "clip.got", work / "gh.got"
    fake_program(fakes, "clip.exe", clip)
    fake_program(fakes, "gh", gh)
    env = export_env(made_key, PATH=f"{fakes}:{TOOLS}")
    r = run([EXPORT, backup], env=env, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    assert clip.read_text() == original, "the one line, with no newline, is what the clipboard got"
    assert original not in r.stdout + r.stderr and "Environments" in r.stderr
    r = run([EXPORT, backup, "--github", "acme/bombadil"], env=env, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    assert gh.read_text() == original
    assert Path(f"{gh}.args").read_text().strip() == "secret set BOMBADIL_SIGNING_KEY --repo acme/bombadil --env release"
    assert original not in r.stdout + r.stderr
    r = run([EXPORT, backup, "--github", "acme/bombadil", "staging"], env=env, stdin=subprocess.DEVNULL)
    assert r.returncode == 0 and Path(f"{gh}.args").read_text().strip().endswith("--env staging")


@needs_gpg
def test_the_export_does_nothing_when_the_passphrase_is_wrong_or_the_key_is_not_the_one_the_repository_trusts(made_key, work):
    backup = made_key["out"] / "master-key-backup.asc.gpg"
    dest = work / "secret.txt"
    r = run([EXPORT, backup, "--file", dest], env=export_env(made_key, BOMBADIL_KEY_PASSPHRASE="not the passphrase"),
            stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "did not open" in r.stderr and not dest.exists()
    # A key made for another repository: its secret does not pass the check the workflows run, so it goes nowhere.
    other = split_key(work, "another")
    r = run([EXPORT, backup, "--file", dest], env={**export_env(made_key), "BOMBADIL_KEYRING_ASC": str(other.asc)},
            stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "did not pass the check" in r.stderr and not dest.exists()
    assert run([EXPORT, work / "nothing.gpg", "--file", dest], env=export_env(made_key)).returncode == 1
    assert run([EXPORT], env=export_env(made_key)).returncode == 1
    assert run([EXPORT, backup, "--sideways"], env=export_env(made_key)).returncode == 1
    assert run([EXPORT, backup, "--github", "nobody"], env=export_env(made_key)).returncode == 1


@needs_gpg
def test_the_export_leaves_no_folder_and_no_agent_behind(made_key, work):
    backup = made_key["out"] / "master-key-backup.asc.gpg"
    tmp = work / "tmp"
    tmp.mkdir()
    r = run([EXPORT, backup, "--file", work / "s.txt"], env=export_env(made_key, TMPDIR=str(tmp)), stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    assert list(tmp.iterdir()) == []


# -- scripts/release/ci-signing-key.sh: the secret a workflow was given is the key the repository trusts -----------------

CI_KEY = RELEASE_DIR / "ci-signing-key.sh"


def secret_of(key: Key, *, master: bool = False) -> str:
    """What make-signing-key.sh writes for the GitHub secret: the secret subkey (or, wrongly, the master), exported, in base64."""
    import base64
    exported = gpg(key.home, "--armor", "--export-secret-keys" if master else "--export-secret-subkeys", key.fpr).stdout
    return base64.b64encode(exported.encode()).decode()


def ci_key(work: Path, secret: str | None, asc: Path, *, now: str | None = None) -> subprocess.CompletedProcess:
    env = {"BOMBADIL_KEYRING_ASC": str(asc), "GITHUB_ACTIONS": "", "GITHUB_STEP_SUMMARY": ""}
    if secret is not None:
        env["SIGNING_KEY"] = secret
    if now:
        env["NOW"] = now
    home = work / "ci-home"
    if home.exists():      # a workflow's home is new for every job
        stop_agents(work)
        shutil.rmtree(home)
    r = run([CI_KEY, home], env=env)
    stop_agents(work)
    return r


def split_key(work: Path, name: str, **kw) -> Key:
    return new_key(work, name, usage="cert", subkey="sign", **kw)


def test_the_secret_that_is_the_signing_subkey_of_the_trusted_key_is_accepted_and_its_fingerprint_is_the_only_output(work):
    k = split_key(work, "owner")
    r = ci_key(work, secret_of(k), k.asc)
    assert r.returncode == 0, r.stderr
    assert r.stdout == f"BOMBADIL_SIGN_KEY={k.fpr}\n"
    assert stat.S_IMODE((work / "ci-home").stat().st_mode) == 0o700
    assert "signs, and the repository's key verifies it" in r.stderr


@pytest.mark.parametrize("secret, message", [
    (None, "empty or not set"),
    ("", "empty or not set"),
    ("bm90IGEga2V5", "is not a key"),
    ("this is not base64 at all!", "is not a key"),
])
def test_an_empty_or_unreadable_secret_stops_and_says_so(work, secret, message):
    k = split_key(work, "owner")
    r = ci_key(work, secret, k.asc)
    assert r.returncode == 1 and message in r.stderr, r.stderr
    assert r.stdout == ""


def test_a_secret_that_holds_the_master_key_is_refused(work):
    k = split_key(work, "owner")
    r = ci_key(work, secret_of(k, master=True), k.asc)
    assert r.returncode == 1 and "holds the master key" in r.stderr


def test_a_secret_of_a_key_the_repository_does_not_trust_is_refused(work):
    owner, other = split_key(work, "owner"), split_key(work, "other")
    r = ci_key(work, secret_of(other), owner.asc)
    assert r.returncode == 1 and f"a key of {other.fpr}" in r.stderr and "none of the keys" in r.stderr


def test_a_key_that_is_one_of_two_in_the_file_is_accepted_whichever_comes_first(work):
    old, new = split_key(work, "old"), split_key(work, "new")
    both = work / "both.asc"
    both.write_text(old.asc.read_text() + new.asc.read_text())
    assert ci_key(work, secret_of(new), both).stdout == f"BOMBADIL_SIGN_KEY={new.fpr}\n"
    assert ci_key(work, secret_of(old), both).stdout == f"BOMBADIL_SIGN_KEY={old.fpr}\n"


def test_a_secret_made_before_the_subkey_was_extended_is_refused_and_says_to_replace_it(work):
    k = split_key(work, "owner", subkey_expire="1y")
    secret = secret_of(k)
    subs = [r for r in colons(gpg(k.home, "--with-colons", "--list-keys", "--with-subkey-fingerprint", k.fpr).stdout) if r[0] == "fpr"]
    gpg(k.home, "--quick-set-expire", k.fpr, "3y", subs[1][9])        # the owner extends the subkey, and exports the public key
    k.asc.write_text(gpg(k.home, "--armor", "--export", k.fpr).stdout)
    r = ci_key(work, secret, k.asc)
    assert r.returncode == 1, r.stdout
    assert "ends before the end the public key file says" in r.stderr and "replace the secret" in r.stderr


def test_a_signing_subkey_that_has_ended_is_refused(work):
    k = split_key(work, "owner", subkey_expire="30d")
    later = str(int(datetime.now(UTC).timestamp()) + 40 * 86400)
    r = ci_key(work, secret_of(k), k.asc, now=later)
    assert r.returncode == 1 and "ended on" in r.stderr and "When the key changes" in r.stderr


def test_a_key_that_ends_within_thirty_days_stops_the_release_and_one_that_ends_within_four_months_only_warns(work):
    near = split_key(work, "near", subkey_expire="20d")
    r = ci_key(work, secret_of(near), near.asc)
    assert r.returncode == 1 and "ends on" in r.stderr
    soon = split_key(work, "soon", subkey_expire="60d")
    r = ci_key(work, secret_of(soon), soon.asc)
    assert r.returncode == 0 and "Extend it with the master key soon" in r.stderr
    assert r.stdout == f"BOMBADIL_SIGN_KEY={soon.fpr}\n"


# -- scripts/build-iso.sh with packages that were built and signed before: it asks for no key, and checks what it is given ------

def build_iso(work: Path, **env) -> subprocess.CompletedProcess:
    return run(["bash", BUILD_ISO], env={"WORK": str(work / "w"), "OUT": str(work / "o"), **env})


def test_an_image_built_from_signed_packages_is_a_release_and_has_no_key(work):
    repo = work / "repo"
    repo.mkdir()
    fpr = "A" * 40
    r = build_iso(work, BOMBADIL_PREBUILT_REPO=str(repo))
    assert r.returncode == 1 and "is for a release build" in r.stderr
    release = {"BOMBADIL_RELEASE": "1", "BOMBADIL_PREBUILT_REPO": str(repo), "BOMBADIL_SIGN_KEY": fpr}
    r = build_iso(work, **release, BOMBADIL_GNUPGHOME=str(work))
    assert r.returncode == 1 and "built with no key" in r.stderr
    r = build_iso(work, **{**release, "BOMBADIL_SIGN_KEY": "nothex"})
    assert r.returncode == 1 and "full fingerprint" in r.stderr
    r = build_iso(work, **{**release, "BOMBADIL_PREBUILT_REPO": str(work / "missing")})
    assert r.returncode == 1 and "is not a folder" in r.stderr
    r = build_iso(work, **release)       # an empty folder: nothing in it verifies
    assert r.returncode == 1 and "do not verify" in r.stderr


# -- replacing a leaked signing subkey, in the two steps docs/architecture/releases.md gives ----------------------------------

def subkey_fprs(home: Path, fpr: str) -> list[str]:
    rows = colons(gpg(home, "--with-colons", "--list-keys", "--with-subkey-fingerprint", fpr).stdout)
    return [r[9] for r in rows if r[0] == "fpr"][1:]       # the first fpr row is the primary key's


def only_subkey(master: Key, sub: str, name: str, work: Path) -> Key:
    """A home that holds the secret of one subkey and no master key, as CI's does."""
    home = make_home(work, name)
    gpg(home, "--import", input=gpg(master.home, "--armor", "--export-secret-subkeys", f"{sub}!").stdout)
    return Key(master.fpr, home, master.asc)


def test_a_leaked_signing_subkey_is_replaced_in_two_releases_and_a_release_signed_by_a_subkey_the_file_revokes_is_refused(work):
    master = new_key(work, "master", usage="cert", subkey="sign")
    old_sub = subkey_fprs(master.home, master.fpr)[0]
    old_signer = only_subkey(master, old_sub, "old-signer", work)

    # Step one: a second subkey is added and the old one is not yet revoked. The release the old subkey signs carries this file.
    gpg(master.home, "--quick-add-key", master.fpr, "ed25519", "sign", "2y")
    new_sub = next(f for f in subkey_fprs(master.home, master.fpr) if f != old_sub)
    both = work / "both.asc"
    both.write_text(gpg(master.home, "--armor", "--export", master.fpr).stdout)
    new_signer = only_subkey(master, new_sub, "new-signer", work)
    step_one = sign_repo(make_repo(work / "one"), old_signer)
    assert verify(step_one, both).returncode == 0, verify(step_one, both).stderr

    # Step two: the old subkey is revoked with the master key. The release the new subkey signs carries this file.
    gpg(master.home, "--command-fd", "0", "--edit-key", master.fpr, input="key 1\nrevkey\ny\n0\n\ny\nsave\n", batch=False)
    revoked = work / "revoked.asc"
    revoked.write_text(gpg(master.home, "--armor", "--export", master.fpr).stdout)
    step_two = sign_repo(make_repo(work / "two"), new_signer)
    assert verify(step_two, revoked).returncode == 0, verify(step_two, revoked).stderr
    # A computer that has the file of step one believes both subkeys and takes the release of step two.
    assert verify(step_two, both).returncode == 0
    # What the revoking file does not accept is a release the old subkey signed: the reason there are two steps.
    r = verify(step_one, revoked)
    assert r.returncode == 1 and "KEY EXPIRED OR REVOKED" in (r.stdout + r.stderr)
    # And a computer that never saw step one does not know the new subkey: step two is a release signed by a key it has not heard of.
    r = verify(step_two, master.asc)
    assert r.returncode == 1
