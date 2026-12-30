"""The VM test harness and the laptop tooling: the smoke script's modes, the boot entries that start them,
scripts/test-vm.sh, the build in a container, scripts/wsl-vm.sh and scripts/vm-tools.

None of it boots anything. The host script is run against stand-ins for QEMU, qemu-img and the
container runtime, and the smoke script's own functions are run in bash with the guest's commands
stood in for. A real run is MODE=update (and the others) of scripts/test-vm.sh, with a VM.
"""

import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import time
from pathlib import Path

import pytest
from payload import PAYLOAD, ROOT

SMOKE = PAYLOAD / "usr/bin/bombadil-smoke"
TEST_VM = ROOT / "scripts/test-vm.sh"
WSL_VM = ROOT / "scripts/wsl-vm.sh"
IN_CONTAINER = ROOT / "scripts/build-in-container.sh"
SMOKE_SIGNING = ROOT / "tests/repo/smoke-signing.sh"
BUILD_ISO = ROOT / "scripts/build-iso.sh"
ENTRIES = ROOT / "iso/efiboot/loader/entries"
VM_TOOLS = ROOT / "scripts/vm-tools"
SCRIPTS = [SMOKE, TEST_VM, WSL_VM, IN_CONTAINER]
RETIRED = "update" + "-in-" + "place"  # spelled in two parts: no file, this one included, may name it


def git_mode(path: Path) -> str:
    r = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-s", "--", str(path)], capture_output=True, text=True
    )
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.split()[0]
    return "100755" if os.access(path, os.X_OK) else "100644"


# -- the scripts parse, and are clean where the repo is -----------------------


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_the_scripts_parse_and_are_executable(script):
    subprocess.run(["bash", "-n", str(script)], check=True)
    assert git_mode(script) == "100755", script.name


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck is not installed")
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_the_scripts_have_no_shellcheck_warnings(script):
    # Warnings and errors. The notes a script has always had (a single-quoted python program, `ls` for the
    # newest file) stay; build-in-container.sh has none at all.
    severity = [] if script == IN_CONTAINER else ["-S", "warning"]
    subprocess.run(["shellcheck", "-x", *severity, str(script)], check=True)


def test_the_signed_image_lab_script_parses_and_is_executable():
    # tests/repo/smoke-signing.sh runs the smoke script's signing checks against real pacman, in a throwaway container.
    subprocess.run(["bash", "-n", str(SMOKE_SIGNING)], check=True)
    assert git_mode(SMOKE_SIGNING) == "100755"


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="shellcheck is not installed")
def test_the_signed_image_lab_script_has_no_shellcheck_warnings():
    subprocess.run(["shellcheck", "-x", str(SMOKE_SIGNING)], check=True)


def test_the_signed_image_lab_script_runs_functions_the_smoke_script_has_and_only_in_a_container():
    text = SMOKE_SIGNING.read_text()
    wanted = re.search(r"^wanted=\(([^)]*)\)", text, re.MULTILINE).group(1).split()
    assert len(wanted) >= 10
    for name in wanted:
        assert smoke_function(name), name
    # Each of the checks the smoke test makes of a signed image is tried by it, passing and failing.
    for name in (
        "repo_requires_signatures",
        "keyring_is_loaded",
        "signed_copy_verifies",
        "unsigned_is_refused",
    ):
        assert name in wanted
        assert text.count(f" {name} ") + text.count(f" {name}\n") >= 2, name
    assert "passes_on_the_machine" in text and "fails_when" in text
    # It installs into the machine it runs on: it will not run anywhere but in a container.
    assert "/.dockerenv" in text and "/run/.containerenv" in text and "exit 2" in text
    # The smoke script's own file is the one it reads; no copy of its checks lives here.
    assert 'smoke="$root/packaging/bombadil/root/usr/bin/bombadil-smoke"' in text


# -- the boot entries and the modes -------------------------------------------


def entry(path: Path) -> dict[str, str]:
    """A systemd-boot entry as {key: value}."""
    out = {}
    for line in path.read_text().splitlines():
        key, _, value = line.partition(" ")
        out[key] = value.strip()
    return out


def entry_files() -> list[Path]:
    return sorted(ENTRIES.glob("*.conf"))


def smoke_word(options: str) -> str | None:
    """The mode a boot entry asks the smoke script for: "" for the plain word, None when there is none."""
    m = re.search(r"(?:^| )bombadil\.smoke(?:=(\S+))?(?: |$)", options)
    return None if m is None else (m.group(1) or "")


def test_the_entries_are_numbered_without_gaps_and_sorted_by_their_names():
    files = entry_files()
    # The safe graphics entry is 10-: after every test entry, so scripts/test-vm.sh and scripts/wsl-vm.sh count the same
    # number of presses down (MENU_DOWN) to an entry as they always have, on an older ISO too.
    assert files[-1].name == "10-bombadil-safe-graphics.conf"
    assert [f.name[:2] for f in files[:-1]] == [f"{n:02d}" for n in range(1, len(files))]
    for f in files:
        assert entry(f)["sort-key"] == f.name[:2], f.name
    assert {smoke_word(entry(f)["options"]) for f in files} >= {
        None,
        "",
        "install",
        "install-encrypted",
        "refresh",
        "install-update",
        "install-recover",
    }


def test_entry_06_is_entry_03_with_another_mode_word():
    three, six = (
        entry(ENTRIES / "03-bombadil-install-test.conf"),
        entry(ENTRIES / "06-bombadil-install-update-test.conf"),
    )
    assert smoke_word(three["options"]) == "install" and smoke_word(six["options"]) == "install-update"
    assert (
        six["options"].replace("bombadil.smoke=install-update", "bombadil.smoke=install") == three["options"]
    )
    assert (six["linux"], six["initrd"]) == (three["linux"], three["initrd"])
    assert six["title"] != three["title"] and six["sort-key"] == "06"


def test_every_test_entry_keeps_its_kernel_output_for_the_serial_log():
    for f in entry_files():
        options = entry(f)["options"]
        if smoke_word(options) is None:
            continue
        assert "console=ttyS0,115200" in options and "quiet" not in options.split(), f.name


def test_every_menu_down_of_the_host_script_lands_on_the_entry_of_its_mode():
    # systemd-boot sorts by sort-key and starts on the default, the first one: MENU_DOWN=n is the entry n below it.
    text = TEST_VM.read_text()
    order = [entry(f)["options"] for f in sorted(entry_files(), key=lambda f: entry(f)["sort-key"])]
    wanted = {"1": "", "2": "install", "3": "install-encrypted", "4": "refresh", "5": "install-update",
              "6": "install-recover"}
    assert set(re.findall(r"MENU_DOWN=(\d+)", text)) == set(wanted)
    for down, word in wanted.items():
        assert smoke_word(order[int(down)]) == word, down
    assert smoke_word(order[0]) is None and "nomodeset" not in order[0]


def test_a_release_build_drops_every_test_entry_and_keeps_the_first_and_the_safe_one():
    import fnmatch

    glob = re.search(r'rm -f "\$profile"/efiboot/loader/entries/(\S+)', BUILD_ISO.read_text()).group(1)
    names = [f.name for f in entry_files()]
    kept = [n for n in names if not fnmatch.fnmatch(n, glob)]
    assert kept == ["01-bombadil.conf", "10-bombadil-safe-graphics.conf"]
    assert [entry(ENTRIES / n)["title"] for n in kept] == ["Bombadil", "Bombadil (safe graphics)"]
    assert not any(smoke_word(entry(ENTRIES / n)["options"]) is not None for n in kept)


def modes_the_smoke_handles() -> set[str]:
    """Every word the smoke script compares its mode with."""
    text = SMOKE.read_text()
    words = set(re.findall(r'"\$mode" (?:==|!=) "?([a-z-]+)"?', text))
    for alternatives in re.findall(r'"\$mode" =~ \^\(([^)]*)\)\$', text):
        words |= set(alternatives.split("|")) - {""}
    return words


def test_what_the_way_back_part_of_the_smoke_calls_is_defined_before_it_runs():
    # It ends the script, so bash has read nothing further down: a function from there is "command not found".
    text = SMOKE.read_text()
    begin = text.index('if [[ "$mode" == "recover" ]]; then')
    block = text[begin:text.index("\ncheck user-exists", begin)]
    words = set(re.findall(r"[a-z_]+", re.sub(r"(?m)(^|\s)#.*$", "", block)))
    late = [f for f in re.findall(r"^([a-z_]+)\(\)", text[begin + len(block):], re.MULTILINE) if f in words]
    assert not late, late


def test_every_mode_word_an_entry_or_the_host_names_is_handled_by_the_smoke():
    handled = modes_the_smoke_handles()
    named = {smoke_word(entry(f)["options"]) for f in entry_files()} - {None, ""}
    named |= set(re.findall(r"bombadil\.smoke=([a-z-]+)", TEST_VM.read_text()))
    assert named, "no mode words found"
    # The installed system starts as undo, update or recover, which the smoke puts on the installed cmdline itself.
    installed = set(re.findall(r"installed_mode=([a-z]+)", SMOKE.read_text()))
    assert installed == {"undo", "update", "recover"}
    assert "bombadil.smoke=$installed_mode" in SMOKE.read_text()
    assert named <= handled | {"install-update"}, named - handled
    # install-update is install in the live part: it becomes install before any check looks at the mode.
    text = SMOKE.read_text()
    assert 'if [[ "$mode" == install-update ]]; then mode=install; installed_mode=update; fi' in text
    assert text.index("mode=install; installed_mode=update") < text.index("check user-exists")
    assert {"install", "install-encrypted", "install-recover", "refresh", "refreshed", "undo", "update", "recover"} <= handled
    # The way back is tried before anything that needs a desktop: two of its starts have none.
    assert text.index('if [[ "$mode" == "recover" ]]; then') < text.index("check user-exists")
    # The header says each of them too.
    for word in named | {"undo", "update", "refreshed", "recover"}:
        assert f"# bombadil.smoke={word}" in text, word


def smoke_snippet(text: str) -> str:
    """The lines that turn the cmdline's word into the mode, ready to run in bash with $mode set."""
    start = text.index("installed_mode=undo\n")
    end = text.index("\n", text.index("round_trip=1"))
    return text[start : end + 1]


@pytest.mark.parametrize(
    "word,mode,installed,round_trip",
    [
        ("install-update", "install", "update", ""),
        ("install", "install", "undo", ""),
        ("update", "update", "undo", "1"),
        ("undo", "undo", "undo", "1"),
        ("refresh", "refresh", "undo", ""),
        ("", "", "undo", ""),
    ],
)
def test_install_update_is_install_and_the_round_trips_skip_the_fake_mail_and_connections(
    word, mode, installed, round_trip
):
    script = f'mode="{word}"\n{smoke_snippet(SMOKE.read_text())}\necho "$mode|$installed_mode|$round_trip"'
    out = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout.strip()
    assert out == f"{mode}|{installed}|{round_trip}"
    assert (
        SMOKE.read_text().count('if [[ -z "$round_trip" ]]; then') == 2
    )  # the mail block and the connect block


def test_the_host_picks_the_entry_whose_mode_it_means():
    """MENU_DOWN counts presses of Down from the first entry: the entry numbers follow the files."""
    modes = [smoke_word(entry(f)["options"]) for f in entry_files()]
    text = TEST_VM.read_text()
    branches = re.split(
        r"^  ([a-z-]+(?:\|[a-z-]+)*)\)\n", text[text.index('case "$mode" in\n  install)') :], flags=re.M
    )
    by_name = dict(zip(branches[1::2], branches[2::2]))
    for branch, word in {
        "install": "install",
        "install-encrypted": "install-encrypted",
        "refresh": "refresh",
        "update": "install-update",
    }.items():
        downs = re.findall(
            r"MENU_DOWN=(\d+) WANT_START=(\S+) (?:RAM=\S+ )?boot (?:live-install|refresh) ", by_name[branch]
        )
        assert len(downs) == 1, branch
        assert modes[int(downs[0][0])] == word, (branch, downs)
        # ...and the host checks the START line of the entry it picked against the same word (a lost key press is seen there).
        assert downs[0][1] == word, (branch, downs)
    assert modes[1] == "" and "MENU_DOWN=1 WANT_START=live boot live " in by_name["live"]


# -- the package checks in the smoke ------------------------------------------


def smoke_function(name: str) -> str:
    """One function of the smoke script, as written (a one-liner or up to its closing brace)."""
    lines = SMOKE.read_text().splitlines()
    for i, line in enumerate(lines):
        m = re.match(rf"^(\s*){re.escape(name)}\(\) \{{", line)
        if not m:
            continue
        if line.rstrip().endswith("}"):
            return line + "\n"
        for j in range(i + 1, len(lines)):
            if lines[j] == f"{m.group(1)}}}":
                return "\n".join(lines[i : j + 1]) + "\n"
    raise AssertionError(f"no function {name} in the smoke script")


def run_functions(
    names: list[str], script: str, *, replace: dict[str, str] | None = None, env: dict | None = None
):
    """The smoke script's own functions `names`, in bash, then `script`. `replace` swaps a path they name."""
    body = "".join(smoke_function(n) for n in names)
    for old, new in (replace or {}).items():
        assert old in body, old
        body = body.replace(old, new)
    return subprocess.run(
        ["bash", "-c", f"set -u\n{body}\n{script}"],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], **(env or {})},
    )


def test_the_package_checks_run_in_every_mode_before_any_mode_block():
    text = SMOKE.read_text()
    checks = [ln for ln in text.splitlines() if ln.startswith("check package-")]
    assert len(checks) >= 20
    first, last = text.index("check package-owns-share-agentd"), text.index("check package-hypr-config-clean")
    for block in (
        'if [[ "$mode" == "install" ]]; then',
        'if [[ "$mode" == "install-encrypted" ]]; then',
        'if [[ "$mode" == "refresh" ]]; then',
        'if [[ "$mode" == "undo" ]]; then',
        'if [[ "$mode" == "update" ]]; then',
        'if [[ "$mode" == "refreshed" ]]; then',
    ):
        assert last < text.index(block), block
    # No mode test around them: they are at the top level of the script, with the live checks.
    assert first > text.index("check idle-cpu idle_share")
    assert "$mode" not in text[first:last]


def test_the_package_checks_name_the_six_owned_paths_and_the_facts_of_the_brief():
    text = SMOKE.read_text()
    for path in (
        "/usr/share/bombadil/bin/agentd",
        "/usr/bin/agentd",
        "/usr/bin/bombadil-install",
        "/usr/lib/systemd/user/bombadil-agentd.service",
        "/etc/sudoers.d/bombadil",
        "/etc/skel/.config/hypr/hyprland.lua",
    ):
        assert f"owned_by_bombadil {path}" in text, path
    for fact in (
        "package-no-missing-files",
        "package-agentd-is-a-link",
        "package-nothing-loose-in-local-bin",
        "package-version-line",
        "package-repo-above-core",
        "package-no-build-path-in-etc",
        "package-repo-db-readable-by-everyone",
        "package-ledger-has-the-listed-units",
        "package-greetd-runs-the-packages-config",
        "package-os-release-logo",
        "package-browser-env",
        "package-sudoers-mode",
        "package-hypr-part-loaded",
        "package-hypr-binds",
        "package-hypr-config-clean",
    ):
        assert f"check {fact} " in text, fact
    assert "pacman -Qk bombadil" in text and "/tmp/bombadil-work" in text
    assert "BROWSER=/usr/bin/bombadil-browser" in text and "systemctl show -p ExecStart greetd" in text
    assert "/usr/share/bombadil/greetd/config.toml" in text and "LOGO=" in text and "prints 440" in text
    assert "check layout-linger " in text and text.index("check layout-linger") > text.index(
        "layout_checks() {"
    )


def enable_list(name: str) -> list[str]:
    path = PAYLOAD / "usr/share/bombadil" / name
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith("#")]


def test_the_smokes_unit_lists_are_the_packages_own():
    text = SMOKE.read_text()
    ledger = re.search(r"listed_units=\((.*?)\)\n", text, re.S).group(1)
    assert sorted(re.findall(r'"([^"]+)"', ledger)) == sorted(
        [f"system {u}" for u in enable_list("enable.system")]
        + [f"user {u}" for u in enable_list("enable.user")]
    )
    assert len(enable_list("enable.system")) + len(enable_list("enable.user")) == 18
    loops = re.findall(r"for u in ([a-z. -]+); do", smoke_function("unit_checks").replace("\\\n", " "))
    system, user, static = (set(words.split()) for words in loops)
    timers = [u for u in enable_list("enable.system") if u.endswith(".timer")]
    assert timers == ["bombadil-updates-check.timer", "btrfs-scrub@-.timer"]
    assert all(f"systemctl is-enabled {t}" in smoke_function("unit_checks") for t in timers)
    assert system == set(enable_list("enable.system")) - set(timers)   # by their whole names: one of them is a socket
    assert user == {u.removesuffix(".service") for u in enable_list("enable.user")}
    # The four that Hyprland starts, the one bombadil-lock does and the prober that agentd starts have no [Install]
    # section, and are not in either list.
    units = PAYLOAD / "usr/lib/systemd/user"
    no_install = {
        p.stem for p in units.glob("*.service") if not re.search(r"^\[Install\]", p.read_text(), re.M)
    }
    assert static == no_install == {"bombadil-agentd", "bombadil-probe", "bombadil-shell", "bombadil-idle", "bombadil-lock",
                                    "bombadil-clipboard"}


def test_the_ledger_check_wants_exactly_the_listed_lines(tmp_path):
    ledger = tmp_path / "enabled-units"
    listed = [
        "system bombadil-brain-watch.service",
        "system bombadil-connect.service",
        "system bombadil-smoke.service",
        "user bombadil-brain.service",
        "user bombadil-browserd.service",
        "user bombadil-mail.service",
    ]

    def run():
        script = (
            f"ledger={ledger}\nlisted_units=({' '.join(chr(34) + u + chr(34) for u in listed)})\nledger_has_the_listed"
        )
        return run_functions(["ledger_has_the_listed"], script)

    ledger.write_text("\n".join(reversed(listed)) + "\n")
    assert run().returncode == 0
    ledger.write_text("\n".join(listed[:-1]) + "\n")
    assert run().returncode != 0
    ledger.write_text("\n".join(listed + ["user bombadil-extra.service"]) + "\n")
    assert run().returncode != 0
    ledger.unlink()
    assert run().returncode != 0


@pytest.mark.parametrize(
    "line,ok",
    [
        ("Bombadil 2026.11.12 (abc1234)", True),
        ("Bombadil 2026.11.12 (abc1234), installed 2 Oct", True),
        ("Bombadil 2026.11.12 (abc1234+update), installed 2 Oct, refreshed 4 Nov", True),
        ("Bombadil (version unknown)", False),
        ("Bombadil 2026.11.12", False),
        ("Bombadil 2026-11-12 (abc1234)", False),
        ("", False),
    ],
)
def test_the_version_line_check_wants_the_shape_of_bombadil_version(line, ok):
    r = run_functions(
        ["version_has_its_shape"], f"as_user() {{ printf '%s\\n' '{line}'; }}\nversion_has_its_shape"
    )
    assert (r.returncode == 0) == ok, r.stdout


@pytest.mark.parametrize(
    "conf,ok",
    [
        (
            "[options]\nSigLevel = Required\n[bombadil]\nInclude = x\n[core]\nInclude = m\n",
            True,
        ),
        ("[options]\n[core]\nInclude = m\n[bombadil]\nInclude = /etc/pacman.d/bombadil.conf\n", False),
        ("[options]\n[core]\nInclude = m\n", False),
        ("[options]\n[bombadil]\nInclude = x\n", False),
    ],
)
def test_the_repo_must_be_above_core_in_pacman_conf(tmp_path, conf, ok):
    path = tmp_path / "pacman.conf"
    path.write_text(conf)
    r = run_functions(["repo_above_core"], "repo_above_core", replace={"/etc/pacman.conf": str(path)})
    assert (r.returncode == 0) == ok


def test_the_update_conf_is_the_options_of_the_real_one_and_only_the_bombadil_section(tmp_path):
    real = ROOT / "iso/pacman.conf"
    out = tmp_path / "update.conf"
    r = run_functions(
        ["write_update_conf"],
        f"update_conf={out}\nwrite_update_conf",
        replace={"/etc/pacman.conf": str(real)},
    )
    assert r.returncode == 0, r.stderr
    lines = out.read_text().splitlines()
    options = real.read_text().split("[options]\n", 1)[1].split("\n[", 1)[0].splitlines()
    assert lines == ["[options]", *options, "", "[bombadil]", "Include = /etc/pacman.d/bombadil.conf"]
    assert [ln for ln in lines if ln.startswith("[")] == ["[options]", "[bombadil]"]
    assert "core" not in out.read_text() and "mirrorlist" not in out.read_text()
    # A pacman.conf with no [options] is no base for one.
    bare = tmp_path / "bare.conf"
    bare.write_text("[core]\nInclude = m\n")
    r = run_functions(
        ["write_update_conf"],
        f"update_conf={out}\nwrite_update_conf",
        replace={"/etc/pacman.conf": str(bare)},
    )
    assert r.returncode != 0


def test_the_migrate_log_check_reads_only_what_this_update_wrote(tmp_path):
    log = tmp_path / "migrate.log"
    old = "2026-11-01T10:00:00+0000 001-pacman-repo FAILED rc=1 no [core]\n"
    new_ok = "2026-11-12T10:00:00+0000 002-os-release-logo changed\n"
    new_bad = "2026-11-12T10:01:00+0000 003-browser-env FAILED rc=1 nope\n"

    def run(before: int):
        return run_functions(["migrate_log_clean"], f"migrate_log={log}\nmigrate_log_clean {before}")

    log.write_text(old + new_ok)
    assert run(1).returncode == 0  # the failure was there before the update
    assert run(0).returncode != 0
    log.write_text(old + new_ok + new_bad)
    assert run(1).returncode != 0
    log.unlink()
    assert run(0).returncode == 0  # a migrate step that had nothing to do logs nothing


@pytest.mark.parametrize(
    "binds,ok",
    [
        (
            '[{"key": "SUPER_L", "release": true}, {"key": "Return"}, {"key": "space"}, {"key": "Escape"}]',
            True,
        ),
        (
            '[{"key": "SUPER_L", "release": false}, {"key": "Return"}, {"key": "space"}, {"key": "Escape"}]',
            False,
        ),
        ('[{"key": "SUPER_L", "release": true}, {"key": "Return"}]', False),
        ("[]", False),
    ],
)
def test_the_binds_check_wants_the_release_bind_and_the_keys_of_bombadils_part(binds, ok):
    r = run_functions(["bombadil_binds"], f"hypr_json() {{ printf '%s' '{binds}'; }}\nbombadil_binds")
    assert (r.returncode == 0) == ok, r.stdout


def test_the_state_check_compares_what_the_command_prints_not_its_exit_status():
    r = run_functions(["prints"], "prints disabled bash -c 'echo disabled; exit 1'")
    assert r.returncode == 0 and r.stdout.strip() == "disabled"
    assert run_functions(["prints"], "prints static echo enabled").returncode != 0


def test_the_stub_check_wants_the_stub_as_the_head_of_the_file_and_the_planted_line_kept(tmp_path):
    skel = tmp_path / "skel.lua"
    lua = tmp_path / "hyprland.lua"
    skel.write_text("-- stub\nlocal ok = pcall(require, 'x')\n")
    line = 'hl.bind("SUPER + F9", hl.dsp.exec_cmd("true")) -- smoke: a line of the person\'s'
    names = ["starts_with_the_stub", "old_file_kept"]

    def run(what: str):
        return run_functions(names, f"skel_lua={skel}\nlua={lua}\n{what}", env={"smoke_user_line": line})

    lua.write_text(skel.read_text() + "\n" + line + "\n")
    assert run("starts_with_the_stub").returncode == 0
    lua.write_text("-- not the stub\n" + line + "\n")
    assert run("starts_with_the_stub").returncode != 0
    # the old file is kept whole: the person's line and Bombadil's start hook
    Path(f"{lua}.before-split").write_text('hl.on("hyprland.start", function() end)\n' + line + "\n")
    assert run("old_file_kept").returncode == 0
    Path(f"{lua}.before-split").write_text('hl.on("hyprland.start", function() end)\n-- ' + line + "\n")
    assert run("old_file_kept").returncode != 0


def test_homefix_step_one_must_be_in_the_state_file(tmp_path):
    state = tmp_path / "home.json"
    names = ["homefix_recorded_step_one"]
    replace = {"/home/user/.local/state/bombadil/home.json": str(state)}
    state.write_text('{"version": 1, "steps": {"1": {"result": "migrated"}, "2": {}}}')
    assert run_functions(names, "homefix_recorded_step_one", replace=replace).returncode == 0
    state.write_text('{"version": 1, "steps": {"2": {}}}')
    assert run_functions(names, "homefix_recorded_step_one", replace=replace).returncode != 0
    state.write_text("{")
    assert run_functions(names, "homefix_recorded_step_one", replace=replace).returncode != 0


def test_the_refresh_plants_a_line_of_the_persons_in_the_old_hyprland_lua_and_the_refreshed_phase_finds_it():
    text = SMOKE.read_text()
    planted = 'hl.bind(\\"SUPER + F9\\", hl.dsp.exec_cmd(\\"true\\")) -- smoke: a line of the person\'s'
    assert f'smoke_user_line="{planted}"' in text
    plant = text[text.index("  plant() {") : text.index("  check refresh-plant plant")]
    assert 'printf \'\\n%s\\n\' "$smoke_user_line" >>"$top/@home/user/.config/hypr/hyprland.lua"' in plant
    refreshed = text[text.index('if [[ "$mode" == "refreshed" ]]; then') :]
    for name in (
        "refresh-homefix-wrote-the-stub",
        "refresh-homefix-kept-the-old-file",
        "refresh-homefix-kept-the-persons-line",
        "refresh-homefix-recorded-step-one",
        "refresh-homefix-hypr-config-ok",
        "refresh-homefix-left-the-sign-in",
    ):
        assert f"check {name} " in refreshed, name
    assert "check refresh-homefix-wrote-the-stub wait_for 90" in refreshed
    assert "check refresh-homefix-recorded-step-one wait_for 90" in refreshed
    # The old system comes back and its own checks run: nothing of the homefix is checked after the undo.
    assert refreshed.index("check refresh-homefix-hypr-config-ok") < refreshed.index("check refresh-undo")


# -- what a signed image has: the smoke's checks of the keys, the signatures and the channel ---------------------------


def smoke_line(prefix: str) -> str:
    """The one line of the smoke script that starts with PREFIX (indent left out), as written."""
    found = [ln.strip() for ln in SMOKE.read_text().splitlines() if ln.strip().startswith(prefix)]
    assert len(found) == 1, (prefix, found)
    return found[0]


def pacman_conf_says(*lines: str) -> str:
    """A bash function that stands in for pacman-conf and prints LINES, one to a line."""
    return "pacman-conf() { printf '%s\\n' " + " ".join(f"'{ln}'" for ln in lines) + "; }\n"


SIGNED = ["PackageRequired", "PackageTrustedOnly", "DatabaseRequired", "DatabaseTrustedOnly"]


@pytest.mark.parametrize(
    "lines,ok",
    [
        (SIGNED, True),
        (["PackageRequired", "PackageTrustedOnly", "DatabaseOptional", "DatabaseTrustedOnly"], False),
        (
            ["PackageOptional", "PackageTrustAll", "DatabaseOptional", "DatabaseTrustAll"],
            False,
        ),  # the old file
        (["PackageRequired", "PackageTrustAll", "DatabaseRequired", "DatabaseTrustAll"], False),
        (["PackageRequired", "PackageTrustedOnly"], False),
        ([], False),
    ],
)
def test_the_signature_check_reads_the_sig_level_pacman_reports_for_the_repository(lines, ok):
    r = run_functions(["repo_requires_signatures"], pacman_conf_says(*lines) + "repo_requires_signatures")
    assert (r.returncode == 0) == ok, r.stdout
    assert "pacman-conf -r bombadil SigLevel" in smoke_function("repo_requires_signatures")


HOST, COPY, CHANNEL = (
    "http://10.0.2.2:8123",
    "file:///var/lib/bombadil/repo",
    "https://example.com/releases/stable",
)


@pytest.mark.parametrize(
    "lines,ok",
    [
        ([HOST, COPY], True),
        ([HOST, CHANNEL, COPY], True),  # a build given an address for releases
        ([COPY], False),  # no host of the VM: the smoke runs in test builds only, and they list it
        ([COPY, HOST], False),  # the copy on the image is the last resort, not the first
        ([HOST], False),
        ([], False),
    ],
)
def test_the_server_check_wants_the_vms_host_first_and_the_copy_on_the_image_last(lines, ok):
    r = run_functions(["repo_has_its_servers"], pacman_conf_says(*lines) + "repo_has_its_servers")
    assert (r.returncode == 0) == ok, r.stdout


NO_RELEASES = "This computer takes no releases from the internet: this build of Bombadil was made with no address for them."


@pytest.mark.parametrize(
    "file_text,says,rc,ok",
    [
        ("# no server in this build\n", NO_RELEASES, 0, True),
        ("# no server in this build\n", "stable", 0, False),
        ("Server = https://example.com/releases/stable\n", "stable", 0, True),
        ("Server = https://example.com/releases/testing\n", "testing", 0, True),
        (
            "Server = https://example.com/releases/testing\n",
            "stable",
            0,
            False,
        ),  # the command read another file
        ("Server = https://example.com/releases/stable\n", NO_RELEASES, 0, False),
        ("Server = https://example.com/releases/stable\n", "stable", 1, False),
    ],
)
def test_the_channel_check_wants_the_command_to_agree_with_the_file(tmp_path, file_text, says, rc, ok):
    chan = tmp_path / "bombadil-channel"
    chan.write_text(file_text)
    script = f"bombadil-channel() {{ printf '%s\\n' '{says}'; return {rc}; }}\nchannel_answers"
    r = run_functions(["channel_answers"], script, replace={"/etc/pacman.d/bombadil-channel": str(chan)})
    assert (r.returncode == 0) == ok, r.stdout


def test_the_channel_command_says_what_the_check_expects_of_a_build_with_no_address():
    # The check reads the words of the real command: a test build's channel file has no server, and the command says so.
    cmd = (PAYLOAD / "usr/bin/bombadil-channel").read_text()
    assert NO_RELEASES in cmd.replace("\n", " ")


@pytest.mark.parametrize(
    "package,says,ok",
    [
        ("bombadil-keyring", "bombadil-keyring", True),
        ("bombadil-keyring", "bombadil", False),
        ("bombadil-keyring", "", False),
    ],
)
def test_the_keyring_owns_its_three_files(package, says, ok):
    r = run_functions(
        ["owned_by_keyring", "keyring_owns_its_files"],
        f"keyring_dir=/keys\npacman() {{ echo '{says}'; }}\nkeyring_owns_its_files",
    )
    assert (r.returncode == 0) == ok, r.stdout
    assert r.stdout.count("/keys/") == (3 if ok else 1)  # a file that is not the keyring's ends the loop
    text = smoke_function("keyring_owns_its_files")
    assert all(name in text for name in ("bombadil.gpg", "bombadil-trusted", "bombadil-revoked"))


@pytest.mark.parametrize(
    "says,rc,ok",
    [
        ("bombadil-keyring: 7 total files, 0 missing files", 0, True),
        ("bombadil-keyring: 7 total files, 1 missing file", 1, False),
        ("error: package 'bombadil-keyring' was not found", 1, False),
    ],
)
def test_the_keyring_check_counts_missing_files_like_the_packages(says, rc, ok):
    r = run_functions(["keyring_complete"], f"pacman() {{ echo '{says}'; return {rc}; }}\nkeyring_complete")
    assert (r.returncode == 0) == ok, r.stdout


FPR = "ABCDEF0123456789ABCDEF0123456789ABCDEF01"


@pytest.mark.parametrize(
    "trusted,listed,validity,ok",
    [
        (f"{FPR}:4:\n", True, "f", True),
        (f"{FPR}:4:\n", True, "u", True),
        (f"{FPR}:4:\n", True, "m", False),  # marginal: pacman will not take a signature from it
        (f"{FPR}:4:\n", True, "e", False),
        (f"{FPR}:4:\n", True, "-", False),  # in the ring, never signed locally: nothing vouches for it
        (f"{FPR}:4:\n", True, "", False),
        (f"{FPR}:4:\n", False, "f", False),  # populate has not run
        ("", True, "f", False),  # a keyring that trusts nothing
        (None, True, "f", False),  # no keyring file
    ],
)
def test_the_key_check_wants_every_trusted_key_in_pacmans_keyring_and_valid_there(
    tmp_path, trusted, listed, validity, ok
):
    if trusted is not None:
        (tmp_path / "bombadil-trusted").write_text(trusted)
    script = f"""keyring_dir={tmp_path}
pacman-conf() {{ echo /nowhere/gnupg; }}
pacman-key() {{ {"true" if listed else "false"}; }}
gpg() {{ printf 'pub:{validity}:255:22:AAAA:1:::m:::scSC:::::ed25519:::0:\\nfpr:::::::::{FPR}:\\n'; }}
keyring_is_loaded"""
    r = run_functions(["keyring_is_loaded"], script)
    assert (r.returncode == 0) == ok, r.stdout


def fake_repo(tmp_path: Path, *, drop: tuple[str, ...] = (), bad: tuple[str, ...] = ()) -> Path:
    """A copy of the repository on the image: what build-package.sh leaves (two packages, two databases, links)."""
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    for name in (
        "bombadil-2026.11.30-1-any.pkg.tar.zst",
        "bombadil-keyring-20261130-1-any.pkg.tar.zst",
        "bombadil.db.tar.zst",
        "bombadil.files.tar.zst",
    ):
        (repo / name).write_bytes(b"data")
        (repo / f"{name}.sig").write_bytes(b"BAD" if name in bad else b"good")
    for link in ("bombadil.db", "bombadil.files"):
        (repo / link).symlink_to(f"{link}.tar.zst")
        (repo / f"{link}.sig").symlink_to(f"{link}.tar.zst.sig")
    for name in drop:
        (repo / name).unlink()
    return repo


@pytest.mark.parametrize(
    "drop,bad,ok",
    [
        ((), (), True),
        (("bombadil-keyring-20261130-1-any.pkg.tar.zst.sig",), (), False),
        (("bombadil.db.sig", "bombadil.db.tar.zst.sig"), (), False),
        ((), ("bombadil.db.tar.zst",), False),  # a signature the machine's keyring does not accept
        ((), ("bombadil-2026.11.30-1-any.pkg.tar.zst",), False),
        (
            (
                "bombadil-keyring-20261130-1-any.pkg.tar.zst",
                "bombadil-keyring-20261130-1-any.pkg.tar.zst.sig",
            ),
            (),
            False,
        ),
        (("bombadil.files", "bombadil.files.sig"), (), False),
    ],
)
def test_the_signed_copy_check_wants_a_signature_that_verifies_on_every_file_pacman_reads(
    tmp_path, drop, bad, ok
):
    repo = fake_repo(tmp_path, drop=drop, bad=bad)
    # The machine's keyring stands in as a function that accepts the signature files that say "good".
    script = 'pacman-key() { [[ "$1" == --verify ]] && grep -q good "$2"; }\nsigned_copy_verifies'
    r = run_functions(["signed_copy_verifies"], script, replace={"/var/lib/bombadil/repo": str(repo)})
    assert (r.returncode == 0) == ok, r.stdout


def test_the_refusals_are_pacmans_and_the_keyrings_with_a_control_before_them(tmp_path):
    """The scratch repository is read with the machine's rules: the control passes, each thing that is not signed is refused."""
    repo = fake_repo(tmp_path / "image")
    (tmp_path / "bombadil.conf").write_text(
        "# the repository file\nSigLevel = Required DatabaseRequired\nInclude = /etc/pacman.d/bombadil-channel\n"
        "Server = file:///var/lib/bombadil/repo\n"
    )
    (tmp_path / "pacman.conf").write_text("[options]\nSigLevel = Required\n[core]\nInclude = m\n")
    scratch = tmp_path / "scratch"

    def run(*, accepts_everything: bool, foreign_verifies: bool = False):
        # A pacman that wants a signature file beside what it reads (SigLevel Required), or reads anything.
        pacman = f"""pacman() {{
  local arg want=""
  for arg in "$@"; do case "$arg" in -Sy) want=db ;; -Sw) want=package ;; esac; done
  {"return 0" if accepts_everything else ""}
  [[ "$want" == db ]] && {{ [[ -e "$scratch/repo/bombadil.db.sig" ]] || {{ echo "error: no bombadil.db.sig"; return 1; }}; return 0; }}
  compgen -G "$scratch/repo/bombadil-keyring-*.sig" >/dev/null || {{ echo "error: failed retrieving .sig"; return 1; }}
}}
gpg() {{ local a out="" prev=""; for a in "$@"; do [[ "$prev" == --output ]] && out=$a; prev=$a; done; [[ -z "$out" ]] || echo foreign > "$out"; }}
gpgconf() {{ :; }}
pacman-key() {{ {"true" if foreign_verifies else 'grep -q foreign "$2" && return 1; true'}; }}
"""
        script = f"scratch={scratch}\n{pacman}\nunsigned_is_refused"
        return run_functions(
            ["scratch_pac", "scratch_repo", "refusals", "unsigned_is_refused"],
            script,
            replace={
                "/var/lib/bombadil/repo": str(repo),
                "/etc/pacman.d/bombadil.conf": str(tmp_path / "bombadil.conf"),
                "/etc/pacman.conf": str(tmp_path / "pacman.conf"),
            },
        )

    r = run(accepts_everything=False)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = r.stdout.splitlines()
    assert lines[0].startswith("control: "), lines
    assert [ln.split(" is refused")[0].split(":")[0] for ln in lines[1:-1]] == [
        "a package with no signature",
        "a database with no signature",
        "a signature by a key this machine does not hold",
    ]
    assert lines[-1].startswith("took ") and lines[-1].endswith(" s")
    assert not scratch.exists()  # nothing is left behind
    # A machine that takes what is not signed fails the check, in the first place it does.
    r = run(accepts_everything=True)
    assert r.returncode != 0 and "was taken" in r.stdout
    # So does one whose keyring accepts a signature by a key it does not hold.
    r = run(accepts_everything=False, foreign_verifies=True)
    assert r.returncode != 0 and "does not hold verified" in r.stdout
    # The scratch repository's own SigLevel is the machine's: the function never writes one.
    code = [
        ln
        for ln in (smoke_function("scratch_repo") + smoke_function("refusals")).splitlines()
        if not ln.lstrip().startswith("#")
    ]
    assert not [ln for ln in code if "SigLevel" in ln]
    assert "/etc/pacman.d/bombadil.conf" in smoke_function("scratch_repo")


def test_the_refusal_check_is_cheap_and_leaves_the_machine_alone():
    text = smoke_function("scratch_pac") + smoke_function("refusals") + smoke_function("scratch_repo")
    # pacman -U would take an unsigned local file (LocalFileSigLevel is Optional): the sync path is the one that asks.
    assert "-Sy" in text and "-Sw" in text and not re.search(r"pacman[^\n]* -U\b|scratch_pac -U", text)
    # Its own database, cache and log, and a keyring read and never written (nothing imports a key).
    for option in (
        '--dbpath "$scratch/db"',
        '--cachedir "$scratch/cache"',
        '--logfile "$scratch/pacman.log"',
    ):
        assert option in smoke_function("scratch_pac"), option
    assert "pacman-key --add" not in text and "--recv" not in text and "--populate" not in text
    # The foreign key's signature goes to the machine's keyring, not to pacman (which would look the key up on a keyserver).
    assert 'pacman-key --verify "$scratch/foreign.pkg.sig"' in text
    # The time it took is in the log of the check, and the host's log gets it as a NOTE line.
    assert 'echo "took $((SECONDS - t0)) s"' in text
    assert (
        'say "NOTE $(tr' in SMOKE.read_text() and "smoke.package-unsigned-is-refused.log" in SMOKE.read_text()
    )


def test_the_signing_checks_are_package_checks_in_every_mode_and_the_old_server_check_is_gone():
    text = SMOKE.read_text()
    first, last = text.index("check package-owns-share-agentd"), text.index("check package-hypr-config-clean")
    block = text[first:last]
    names = [
        "package-repo-has-its-servers",
        "package-repo-requires-signatures",
        "package-owns-channel",
        "package-channel-answers",
        "package-keyring-owns-its-files",
        "package-keyring-no-missing-files",
        "package-keyring-is-loaded",
        "package-signed-copy-verifies",
        "package-unsigned-is-refused",
    ]
    at = [block.index(f"check {n} ") for n in names]
    assert at[1] > at[0] and at[4:] == sorted(at[4:]) and at[4] > at[3]
    assert "$mode" not in block
    # The old check only looked for the copy on the image: it lets a repository that asks for nothing pass.
    assert "grep -qx 'file:///var/lib/bombadil/repo'" not in text
    assert "TrustAll" not in text.replace("Optional|TrustAll", "")


def test_the_trusted_keys_are_printed_in_the_words_the_host_reads_them_by():
    # scripts/test-vm.sh (MODE=update) reads the keys the image trusts from the install's log before it builds the update.
    smoke, host = SMOKE.read_text(), TEST_VM.read_text()
    said = re.search(r'say "NOTE (the image trusts )\$\(cut -d: -f1 "\$keyring_dir/bombadil-trusted"', smoke)
    assert said, "the smoke does not print what the image trusts"
    read = re.search(r"sed -n 's/\^BOMBADIL-SMOKE: NOTE ([^/]+)//p'", host)
    assert read and read.group(1) == said.group(1)
    assert "$out/live-install.serial.log" in host


GOOD_UPDATE_LOG = """:: Synchronizing package databases...
 bombadil downloading...
:: Starting full system upgrade...
resolving dependencies...
looking for conflicting packages...

Package (1)        Old Version   New Version   Net Change  Download Size

bombadil/bombadil  2026.11.30-1  2026.11.30-2    0.01 MiB       3.40 MiB

Total Download Size:   3.40 MiB
Total Installed Size:  6.16 MiB
Net Upgrade Size:      0.01 MiB

:: Proceed with installation? [Y/n]
:: Retrieving packages...
 bombadil-2026.11.30-2-any downloading...
checking keyring...
checking package integrity...
loading package files...
checking for file conflicts...
:: Processing package changes...
upgrading bombadil...
:: Running post-transaction hooks...
"""
# What pacman 7 printed on a machine given a repository signed by a key it does not hold (a real run).
UNKNOWN_KEY_LOG = """:: Synchronizing package databases...
 bombadil downloading...
error: bombadil: key "EC1DBAE8D4593A683A86A75104FC3F9AD31A263A" is unknown
:: Import PGP key EC1DBAE8D4593A683A86A75104FC3F9AD31A263A? [Y/n] error: key "EC1DBAE8D4593A683A86A75104FC3F9AD31A263A" could not be looked up remotely
error: failed to synchronize all databases (invalid or corrupted database (PGP signature))
"""


@pytest.mark.parametrize(
    "log,ok",
    [
        (GOOD_UPDATE_LOG, True),
        (UNKNOWN_KEY_LOG, False),
        (GOOD_UPDATE_LOG + 'warning: signature from "x" is unknown trust\n', False),
        (GOOD_UPDATE_LOG.replace("checking package integrity...\n", ""), False),  # nothing was checked
        (
            GOOD_UPDATE_LOG.replace(" bombadil downloading...\n", "").replace(
                "bombadil/bombadil ", "core/other "
            ),
            False,
        ),
        (
            GOOD_UPDATE_LOG.replace(
                "checking keyring...", "error: bombadil: signature from someone is unknown trust"
            ),
            False,
        ),
        ("", False),
    ],
)
def test_the_update_check_wants_pacman_to_have_checked_what_it_installed_and_to_say_nothing_of_trust(
    tmp_path, log, ok
):
    path = tmp_path / "update.log"
    path.write_text(log)
    script = f"{smoke_line('signature_trouble=')}\nsignature_was_checked"
    r = run_functions(["signature_was_checked"], script, replace={"/tmp/update-pacman.log": str(path)})
    assert (r.returncode == 0) == ok, r.stdout


def test_a_refused_update_says_which_key_it_wants_and_only_for_a_refused_signature(tmp_path):
    path = tmp_path / "update.log"

    def run(log: str, rc: int):
        script = (
            f"{smoke_line('signature_trouble=')}\nupdate_conf=/x\n"
            f"pacman() {{ printf '%s' {shlex.quote(log)}; return {rc}; }}\nupdate_package"
        )
        return run_functions(["update_package"], script, replace={"/tmp/update-pacman.log": str(path)})

    # pacman writes the log itself; the stand-in prints it, which the function sends to the file.
    r = run(UNKNOWN_KEY_LOG, 1)
    assert r.returncode == 1 and "out/dev-signing" in r.stdout
    r = run("error: failed to commit transaction (conflicting files)\n", 1)
    assert r.returncode == 1 and "out/dev-signing" not in r.stdout
    r = run(GOOD_UPDATE_LOG, 0)
    assert r.returncode == 0 and "out/dev-signing" not in r.stdout


def test_the_update_block_does_what_the_brief_says_in_the_order_it_says():
    text = SMOKE.read_text()
    block = text[
        text.index('if [[ "$mode" == "update" ]]; then') : text.index('if [[ "$mode" == "refreshed" ]]; then')
    ]
    order = [
        "update-restore-point",
        "update-turn-a-unit-off",
        "update-host-serves-the-package",
        "update-host-serves-a-signature",
        "update-conf-written",
        "update-pacman-runs",
        "update-signature-was-checked",
        "update-version-is-the-served-build",
        "update-package-version-changed",
        "update-package-owns-agentd",
        "update-package-no-missing-files",
        "update-repo-requires-signatures",
        "update-repo-has-its-servers",
        "update-keyring-is-loaded",
        "update-migrate-log-clean",
        "update-hyprland-runs",
        "update-hypr-config-ok",
        "update-bar-layer",
        "update-bar-answers",
        "update-ledger-unchanged",
        "update-undo ",
        "update-undo-brought-the-old-version-back",
        "update-undo-brought-the-old-package-back",
        "update-home-keeps-the-stub",
    ]
    at = [block.index(f"check {name}") for name in order]
    assert at == sorted(at), [n for n, a, b in zip(order, at, sorted(at)) if a != b]
    assert "unit_checks update" in block and "reboot_for_phase_two" in block
    # The restore point is taken before the unit is turned off, so the undo brings the unit back on.
    assert block.index("update-restore-point") < block.index("update-turn-a-unit-off")
    assert 'snapshots.Snapshots().create("turn:1: smoke update")' in block
    # A user unit enabled for everyone is turned off with --global; --user would leave the link.
    assert 'systemctl --global disable "$off_unit"' in block
    assert not re.search(r"^\s*check .*systemctl --user disable", text, re.M)
    # Only [options] and [bombadil]: no route to the Arch mirrors from the VM.
    assert (
        "Include = /etc/pacman.d/bombadil.conf" in block
        and 'pacman --config "$update_conf" -Syu --noconfirm' in block
    )
    assert "+update)" in block and "10.0.2.2:8123" in block
    # And the repository file's own SigLevel (Required) is what judges the served package: the update's pacman.conf sets none,
    # and the run does not loosen one for itself.
    assert not [ln for ln in block.splitlines() if "SigLevel" in ln and not ln.lstrip().startswith("#")]
    assert (
        "--force" not in block
        and "--overwrite" not in block
        and "SigLevel" not in smoke_function("write_update_conf")
    )
    # The first boot hands what it saw to the second through the home folder, which an undo does not roll
    # back.
    assert "/home/user/.bombadil-smoke-update-was" in block and 'rm -f "$phase" "$was_file"' in block
    # Its own checks stay out of the undo round trip's (the brain, the layout).
    assert "brain" not in block and "layout_checks" not in block


def test_the_undo_the_refresh_and_the_update_end_their_first_boot_the_same_way():
    text = SMOKE.read_text()
    assert (
        text.count("reboot_for_phase_two\n") == 3
    )  # the undo, the refresh and the update; the definition is the 4th
    assert text.count("phase=/home/user/.bombadil-smoke-phase") == 1
    helper = smoke_function("reboot_for_phase_two")
    assert (
        'say "REBOOT pass=$ok fail=$fail"' in helper and "systemctl reboot" in helper and "exit 0" in helper
    )


# -- scripts/test-vm.sh, run against stand-ins --------------------------------

STUB_QEMU = r"""#!/usr/bin/env bash
# Stands in for qemu-system-x86_64: records what it was asked, looks at the host's server the way the guest
# would, and writes the lines the real smoke run prints into the serial log the host script reads.
echo "$*" >> "$STUB/qemu.calls"
log=""
for a in "$@"; do [[ "$a" == *logfile=* ]] && log="${a##*logfile=}"; done
if [[ " $* " == *usb-storage* ]]; then
  printf '%s\n' "Boot in 3s" >> "$log"
  # A menu that took one key press too few starts the entry before the one meant: STUB_WRONG_TIMES boots do that.
  wrong=$(cat "$STUB/wrong.count" 2>/dev/null || echo 0)
  if (( wrong < ${STUB_WRONG_TIMES:-0} )); then
    echo $((wrong + 1)) > "$STUB/wrong.count"
    printf '%s\n' "BOMBADIL-SMOKE: START mode=refresh" "BOMBADIL-SMOKE: DONE pass=1 fail=2" >> "$log"
    exit 0
  fi
  entry="$MODE"; [[ "$MODE" != update ]] || entry=install-update; [[ "$MODE" != recover ]] || entry=install-recover
  printf '%s\n' "BOMBADIL-SMOKE: START mode=$entry" >> "$log"
  # The smoke test's own line for the keys the image trusts, with the carriage return a serial console ends its lines with.
  [[ -z "${STUB_TRUSTS:-}" ]] || printf 'BOMBADIL-SMOKE: NOTE the image trusts %s \r\n' "$STUB_TRUSTS" >> "$log"
  printf '%s\n' "BOMBADIL-SMOKE: PASS install" "BOMBADIL-SMOKE: PASS install-recover" \
    "BOMBADIL-SMOKE: DONE pass=1 fail=0" >> "$log"
elif [[ "$MODE" == recover ]]; then
  [[ -z "${STUB_NO_MENU:-}" ]] && echo "  Go back to before: break the desktop" >> "$log"
  printf '%s\n' "BOMBADIL-SMOKE: REBOOT pass=2 fail=${STUB_REBOOT_FAIL:-0}" "BOMBADIL-SMOKE: DONE pass=3 fail=0" >> "$log"
else
  python3 -c 'import urllib.request as u
opener = u.build_opener(u.ProxyHandler({}))
print(len(opener.open("http://127.0.0.1:8123/bombadil.db", timeout=5).read()))' >> "$STUB/served" 2>&1
  printf '%s\n' "BOMBADIL-SMOKE: REBOOT pass=2 fail=${STUB_REBOOT_FAIL:-0}" \
    "BOMBADIL-SMOKE: DONE pass=3 fail=0" >> "$log"
fi
"""
STUB_QEMU_IMG = r"""#!/usr/bin/env bash
echo "$*" >> "$STUB/qemu-img.calls"
[[ "$1" == create ]] && : > "${@: -2:1}"
exit 0
"""
STUB_DOCKER = r"""#!/usr/bin/env bash
# Stands in for docker: records its arguments, one per line, and leaves a repository where the build would.
printf '%s\n' "$@" > "$STUB/docker.args"
for ((i = 1; i <= $#; i++)); do
  if [[ "${!i}" == -v ]]; then j=$((i + 1)); [[ "${!j}" == *:/src ]] && src="${!j%:/src}"; fi
done
mkdir -p "$src/out/repo"; echo db > "$src/out/repo/bombadil.db"
"""
ENTRY_TEXT = b"options archisobasedir=%INSTALL_DIR% console=ttyS0,115200 bombadil.smoke=install-update\n"
ISO_NAME = "bombadil-2026.01.02-x86_64.iso"
# Fingerprints are 40 capital hex digits: the development key in out/dev-signing, and one that signed some other image.
DEV_KEY = "0123456789ABCDEF0123456789ABCDEF01234567"
OTHER_KEY = "FEDCBA9876543210FEDCBA9876543210FEDCBA98"


def port_free(port: int) -> bool:
    with socket.socket() as s:
        s.setsockopt(
            socket.SOL_SOCKET, socket.SO_REUSEADDR, 1
        )  # as http.server does: a closed connection is not a user
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def wait_closed(port: int) -> bool:
    """Nothing listens on the port (the script's exit trap has had a moment to end the server)."""
    for _ in range(40):
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return True
        time.sleep(0.1)
    return False


class Host:
    """A copy of the host scripts with stand-ins for QEMU, qemu-img and the container runtime on the path."""

    def __init__(self, tmp_path: Path, *, entry: bool = True, key: bool = True):
        self.tree = tmp_path / "tree"
        self.stub = tmp_path / "stub"
        (self.tree / "scripts").mkdir(parents=True)
        (self.stub / "bin").mkdir(parents=True)
        for name in ("test-vm.sh", "build-in-container.sh", "qmp.py"):
            shutil.copy2(ROOT / "scripts" / name, self.tree / "scripts" / name)
        for name, body in (
            ("qemu-system-x86_64", STUB_QEMU),
            ("qemu-img", STUB_QEMU_IMG),
            ("docker", STUB_DOCKER),
        ):
            f = self.stub / "bin" / name
            f.write_text(body)
            f.chmod(f.stat().st_mode | stat.S_IXUSR)
        subprocess.run(["git", "init", "-q", str(self.tree)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(self.tree),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "x",
            ],
            check=True,
        )
        self.commit = subprocess.run(
            ["git", "-C", str(self.tree), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.iso = tmp_path / ISO_NAME
        self.iso.write_bytes(
            b"\0" * 2048 + (ENTRY_TEXT if entry else b"options console=ttyS0,115200 bombadil.smoke\n")
        )
        self.firmware = tmp_path / "OVMF_CODE.fd"
        self.firmware.write_bytes(b"\0")
        self.disk = self.tree / "out/test/disk.qcow2"
        # What the build of the ISO left (scripts/build-package.sh makes the development key on a first build and keeps it).
        self.signing = self.tree / "out/dev-signing"
        if key:
            self.signing.mkdir(parents=True)
            (self.signing / "fingerprint").write_text(DEV_KEY + "\n")
            (self.signing / "public.asc").write_text("a public key\n")

    def run(self, mode: str, **env: str) -> subprocess.CompletedProcess:
        full = {
            "PATH": f"{self.stub / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.stub),
            "STUB": str(self.stub),
            "MODE": mode,
            "ISO": str(self.iso),
            "OVMF_CODE": str(self.firmware),
            "TIMEOUT": "60",
            "CONTAINER_RUNTIME": str(self.stub / "bin/docker"),
            "STUB_TRUSTS": DEV_KEY,  # the keys the image says it trusts: the one in out/dev-signing
            **env,
        }
        return subprocess.run(
            ["bash", str(self.tree / "scripts/test-vm.sh")],
            env=full,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def calls(self, name: str) -> list[str]:
        f = self.stub / name
        return f.read_text().splitlines() if f.exists() else []


def test_mode_update_refuses_an_iso_without_the_entry_before_anything_is_touched(tmp_path):
    host = Host(tmp_path, entry=False)
    host.disk.parent.mkdir(parents=True)
    host.disk.write_bytes(b"a disk someone cares about")
    r = host.run("update")
    assert r.returncode == 2
    assert (
        "has no boot entry for bombadil.smoke=install-update" in r.stdout
        and "BOMBADIL_TEST_ENTRIES=1" in r.stdout
    )
    assert host.disk.read_bytes() == b"a disk someone cares about"
    assert (
        host.calls("qemu-img.calls") == []
        and host.calls("qemu.calls") == []
        and not (host.stub / "docker.args").exists()
    )


def test_mode_update_with_reuse_disk_needs_the_disk_an_earlier_run_left(tmp_path):
    host = Host(tmp_path)
    r = host.run("update", REUSE_DISK="1")
    assert r.returncode == 2 and "REUSE_DISK=1 needs" in r.stdout
    assert host.calls("qemu-img.calls") == [] and host.calls("qemu.calls") == []


def test_mode_update_needs_the_development_key_before_anything_is_touched(tmp_path):
    # The package is signed with the key in out/dev-signing, which the build of the ISO made. A folder that is gone would be
    # made anew by the build with a key no image trusts, so the run stops before the install, and says why.
    host = Host(tmp_path, key=False)
    host.disk.parent.mkdir(parents=True)
    host.disk.write_bytes(b"a disk someone cares about")
    r = host.run("update")
    assert r.returncode == 2
    assert "out/dev-signing holds no key" in r.stdout and "scripts/build-in-container.sh" in r.stdout
    assert host.disk.read_bytes() == b"a disk someone cares about"
    assert host.calls("qemu-img.calls") == [] and host.calls("qemu.calls") == []
    assert not (host.stub / "docker.args").exists()
    # A key file with nothing in it is no key either.
    host.signing.mkdir(parents=True)
    (host.signing / "fingerprint").write_text("")
    assert host.run("update").returncode == 2


@pytest.mark.skipif(not port_free(8123), reason="port 8123 is in use here")
def test_mode_update_stops_before_the_build_when_the_image_trusts_another_key(tmp_path):
    # The install's smoke test printed the keys the image trusts. The update is signed with out/dev-signing, so it has to be one of
    # them, and a run that finds it is not does not wait for a VM to say "unknown trust" at the end of a long boot.
    host = Host(tmp_path)
    r = host.run("update", STUB_TRUSTS=OTHER_KEY)
    assert r.returncode == 2
    assert OTHER_KEY in r.stdout and DEV_KEY in r.stdout and "another development key" in r.stdout
    assert not (host.stub / "docker.args").exists(), "the package was built all the same"
    qemu = host.calls("qemu.calls")
    assert len(qemu) == 1 and "usb-storage" in qemu[0]  # the install ran, the installed disk never booted
    assert wait_closed(8123)
    # An image that trusts several keys (a replaced key rides along with the new one) is fine when ours is one of them.
    host = Host(tmp_path / "again")
    r = host.run("update", STUB_TRUSTS=f"{OTHER_KEY} {DEV_KEY}")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.skipif(not port_free(8123), reason="port 8123 is in use here")
def test_a_menu_that_lost_a_key_press_is_started_again_before_the_smoke_test_has_touched_the_disk(tmp_path):
    # One Down too few picks the entry before the one meant (the refresh test where the update was meant), which is seen on
    # the smoke test's START line. The boot is started again, up to three times, and the run goes on with the right entry.
    host = Host(tmp_path)
    r = host.run("update", STUB_WRONG_TIMES="2")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("a key press was lost") == 2
    assert "started mode=refresh and not mode=install-update" in r.stdout and "try 2 of 3" in r.stdout
    qemu = host.calls("qemu.calls")
    assert len(qemu) == 4 and sum("usb-storage" in q for q in qemu) == 3  # three installs started, one installed disk
    assert host.calls("qemu-img.calls") and len(host.calls("qemu-img.calls")) == 1  # the disk is made once
    # A menu that never takes the key ends the run; it does not go on with the wrong entry.
    host = Host(tmp_path / "never")
    r = host.run("update", STUB_WRONG_TIMES="9")
    assert r.returncode == 1
    assert "the menu never started mode=install-update" in r.stdout
    assert len(host.calls("qemu.calls")) == 3 and not (host.stub / "docker.args").exists()
    assert wait_closed(8123)


@pytest.mark.skipif(not port_free(8123), reason="port 8123 is in use here")
def test_mode_update_goes_on_when_the_image_did_not_say_what_it_trusts(tmp_path):
    # An ISO whose smoke test does not print the line (or a reused disk, whose install log is gone) has nothing to compare.
    host = Host(tmp_path)
    r = host.run("update", STUB_TRUSTS="")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (host.stub / "docker.args").exists()


def test_the_host_script_signs_with_the_folder_the_container_keeps_and_names_no_other():
    # build-in-container.sh refuses BOMBADIL_DEV_KEY_DIR (it is not passed into the container): the key lives in out/dev-signing.
    code = "\n".join(ln for ln in TEST_VM.read_text().splitlines() if not ln.lstrip().startswith("#"))
    assert "BOMBADIL_DEV_KEY_DIR" not in code and "BOMBADIL_SIGN_KEY" not in code and "gnupg" not in code
    assert 'dev_key_file="$root/out/dev-signing/fingerprint"' in code
    header = TEST_VM.read_text().split("set -euo pipefail")[0]
    assert "out/dev-signing" in header and "signed" in header
    assert "trusted without a signature" not in TEST_VM.read_text()
    assert "Optional TrustAll" not in TEST_VM.read_text()
    # The key is looked for before the first thing that changes anything, and the images' keys are compared before the build.
    text = TEST_VM.read_text()
    assert text.index("need_dev_key\n    if") < text.index(
        'rm -f "$disk"; qemu-img create', text.index("  update)\n")
    )
    serve = text[text.index("serve_update() {") : text.index("\n}\n", text.index("serve_update() {"))]
    assert serve.index("dev_key_is_the_images || exit 2") < serve.index("build-in-container.sh")


@pytest.mark.skipif(not port_free(8123), reason="port 8123 is in use here")
@pytest.mark.parametrize("reuse", [False, True], ids=["install-then-update", "reuse-the-disk"])
def test_mode_update_builds_a_newer_package_serves_it_while_the_vm_runs_and_stops_the_server(tmp_path, reuse):
    host = Host(tmp_path)
    if reuse:
        host.disk.parent.mkdir(parents=True)
        host.disk.write_bytes(b"installed")
    r = host.run("update", **({"REUSE_DISK": "1"} if reuse else {}))
    assert r.returncode == 0, r.stdout + r.stderr
    # The package is built in the container, with the commit that says +update, a release that is the time
    # now, and
    # the ISO's own day as its version.
    args = host.calls("docker.args")
    env = {a.split("=", 1)[0]: a.split("=", 1)[1] for a in args if re.match(r"^BOMBADIL_[A-Z]+=", a)}
    assert env["BOMBADIL_COMMIT"] == f"{host.commit}+update"
    assert env["BOMBADIL_PKGVER"] == "2026.01.02" and int(env["BOMBADIL_PKGREL"]) > 1_700_000_000
    # With the host of the VM listed first in its repository file, as the image's file has it: pacman would replace the
    # unmodified file on the disk with one that lacks the line if the update did not carry it. The harness's own
    # environment has none of it, so it is the script that sets it.
    assert "BOMBADIL_DEV_SERVER=1" in args
    joined = "\n".join(args)
    assert "pacman -Syu --noconfirm --needed fakeroot binutils" in joined
    assert "build-package.sh /src/out/repo" in joined and "build-iso.sh" not in joined
    # It is signed by the build, with the development key in out/dev-signing (the folder the checkout shares with the container),
    # and the run says which. The settings of a release are not the harness's, and no key folder is handed to the container.
    assert f"signed with the development key {DEV_KEY}" in r.stdout
    assert (
        "-v" in args and f"{host.tree}:/src" in args and not [a for a in args if "BOMBADIL_DEV_KEY_DIR" in a]
    )
    assert not [
        a for a in args if a.startswith(("BOMBADIL_SIGN_KEY", "BOMBADIL_RELEASE", "BOMBADIL_GNUPGHOME"))
    ]
    # The installed disk starts with the server up (the guest's own request in the stand-in succeeded), the
    # install before it only when the disk is not reused, and the server is gone when the script is.
    qemu = host.calls("qemu.calls")
    assert len(qemu) == (1 if reuse else 2)
    assert "usb-storage" not in qemu[-1] and "disk.qcow2" in qemu[-1]
    if not reuse:
        assert "usb-storage" in qemu[0]
        assert host.calls("qemu-img.calls")[0].startswith("create -q -f qcow2")
    assert host.calls("served") == ["3"]  # the bytes of the stand-in's bombadil.db
    assert wait_closed(8123)


@pytest.mark.skipif(not port_free(8123), reason="port 8123 is in use here")
def test_mode_update_fails_when_the_first_boot_of_the_installed_system_did_not_finish_clean(tmp_path):
    host = Host(tmp_path)
    host.disk.parent.mkdir(parents=True)
    host.disk.write_bytes(b"installed")
    r = host.run("update", REUSE_DISK="1", STUB_REBOOT_FAIL="2")
    assert r.returncode == 1 and "did not finish clean" in r.stdout
    assert wait_closed(8123)


@pytest.mark.parametrize("env,code,said", [({}, 0, ""), ({"STUB_NO_MENU": "1"}, 1, "never showed the way back")],
                         ids=["goes-back", "no-menu"])
def test_mode_recover_installs_and_then_waits_for_the_way_back(tmp_path, env, code, said):
    host = Host(tmp_path)
    host.iso.write_bytes(b"\0" * 2048 + b"options bombadil.smoke=install-recover\n")
    r = host.run("recover", **env)
    assert r.returncode == code, r.stdout + r.stderr
    assert said in r.stdout
    qemu = host.calls("qemu.calls")
    assert len(qemu) == 2 and "usb-storage" in qemu[0] and "-no-reboot" in qemu[0]
    # The installed system restarts on its own: the disk boots without -no-reboot.
    assert "usb-storage" not in qemu[1] and "-no-reboot" not in qemu[1]


def test_mode_recover_fails_when_a_start_between_the_restarts_did_not_finish_clean(tmp_path):
    host = Host(tmp_path)
    host.iso.write_bytes(b"\0" * 2048 + b"options bombadil.smoke=install-recover\n")
    r = host.run("recover", STUB_REBOOT_FAIL="1")
    assert r.returncode == 1, r.stdout


def test_build_in_container_builds_only_the_package_for_the_package_argument_and_refuses_others(tmp_path):
    host = Host(tmp_path)
    env = {
        "PATH": f"{host.stub / 'bin'}:{os.environ['PATH']}",
        "STUB": str(host.stub),
        "HOME": str(host.stub),
        "CONTAINER_RUNTIME": str(host.stub / "bin/docker"),
    }
    script = host.tree / "scripts/build-in-container.sh"
    r = subprocess.run(["bash", str(script), "package"], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (host.tree / "out/repo/bombadil.db").is_file()
    args = host.calls("docker.args")
    assert "build-package.sh /src/out/repo" in "\n".join(args) and "build-iso.sh" not in "\n".join(args)
    assert "BOMBADIL_PKGREL=1" in args and f"BOMBADIL_COMMIT={host.commit}" in args
    # A package nobody asked to list the host of a test VM does not: the switch is not passed unless it is set.
    assert not [a for a in args if a.startswith("BOMBADIL_DEV_SERVER")]
    # The image build is what no argument asks for, as it always was.
    shutil.rmtree(host.tree / "out")
    (host.stub / "docker.args").unlink()
    assert subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True).returncode == 0
    joined = "\n".join(host.calls("docker.args"))
    assert (
        "build-iso.sh" in joined
        and "archiso git nodejs npm fakeroot binutils" in joined
        and "build-package.sh" not in joined
    )
    r = subprocess.run(["bash", str(script), "bogus"], env=env, capture_output=True, text=True)
    assert r.returncode == 2 and "usage" in r.stderr


def test_build_in_container_passes_the_package_version_it_was_given_through(tmp_path):
    host = Host(tmp_path)
    env = {
        "PATH": f"{host.stub / 'bin'}:{os.environ['PATH']}",
        "STUB": str(host.stub),
        "HOME": str(host.stub),
        "CONTAINER_RUNTIME": str(host.stub / "bin/docker"),
        "BOMBADIL_PKGVER": "2026.02.03",
        "BOMBADIL_PKGREL": "17",
        "BOMBADIL_COMMIT": "abc1234+update",
        "BOMBADIL_DEV_SERVER": "1",
    }
    subprocess.run(
        ["bash", str(host.tree / "scripts/build-in-container.sh"), "package"],
        env=env,
        check=True,
        capture_output=True,
    )
    args = host.calls("docker.args")
    assert {"BOMBADIL_PKGVER=2026.02.03", "BOMBADIL_PKGREL=17", "BOMBADIL_COMMIT=abc1234+update"} <= set(args)
    # The switch for the test VM's repository file goes into the container too, where the package is built.
    assert "BOMBADIL_DEV_SERVER=1" in args


def test_build_in_container_gives_the_dev_server_switch_to_a_package_build_and_to_no_image_build(tmp_path):
    # The switch is for the package of a test VM. An image build decides it from BOMBADIL_TEST_ENTRIES (build-iso.sh sets
    # it for a test build, and drops it for a release), so one left in the shell is not even handed to a release build.
    host = Host(tmp_path)
    env = {
        "PATH": f"{host.stub / 'bin'}:{os.environ['PATH']}",
        "STUB": str(host.stub),
        "HOME": str(host.stub),
        "CONTAINER_RUNTIME": str(host.stub / "bin/docker"),
        "BOMBADIL_DEV_SERVER": "1",
    }
    script = host.tree / "scripts/build-in-container.sh"

    def container_args(*argv: str, **extra: str) -> list[str]:
        (host.stub / "docker.args").unlink(missing_ok=True)
        r = subprocess.run(
            ["bash", str(script), *argv], env={**env, **extra}, capture_output=True, text=True, check=False
        )
        assert r.returncode == 0, r.stderr
        return host.calls("docker.args")

    assert "BOMBADIL_DEV_SERVER=1" in container_args("package")
    for argv in ((), ("iso",)):
        args = container_args(*argv)
        assert "build-iso.sh" in "\n".join(args) and not [
            a for a in args if a.startswith("BOMBADIL_DEV_SERVER")
        ], argv
    args = container_args(BOMBADIL_TEST_ENTRIES="1")
    assert "BOMBADIL_TEST_ENTRIES=1" in args and not [a for a in args if a.startswith("BOMBADIL_DEV_SERVER")]


def test_build_in_container_hands_on_the_switch_that_leaves_the_driver_sets_out(tmp_path):
    host = Host(tmp_path)
    env = {
        "PATH": f"{host.stub / 'bin'}:{os.environ['PATH']}",
        "STUB": str(host.stub),
        "HOME": str(host.stub),
        "CONTAINER_RUNTIME": str(host.stub / "bin/docker"),
    }
    script = host.tree / "scripts/build-in-container.sh"
    for extra, want in (({}, False), ({"BOMBADIL_NO_DRIVERS": "1"}, True)):
        (host.stub / "docker.args").unlink(missing_ok=True)
        subprocess.run(["bash", str(script)], env={**env, **extra}, capture_output=True, check=True)
        assert ("BOMBADIL_NO_DRIVERS=1" in host.calls("docker.args")) is want


def test_build_in_container_builds_a_release_image_from_signed_packages_with_no_key_in_the_container(tmp_path):
    # The key is in the container that builds and signs the packages, and never in the one that installs npm packages as root.
    host = Host(tmp_path)
    env = {
        "PATH": f"{host.stub / 'bin'}:{os.environ['PATH']}",
        "STUB": str(host.stub),
        "HOME": str(host.stub),
        "CONTAINER_RUNTIME": str(host.stub / "bin/docker"),
        "BOMBADIL_RELEASE": "1",
        "BOMBADIL_SIGN_KEY": "A" * 40,
        "BOMBADIL_RELEASES_URL": "https://example.com/releases/download",
    }
    script = host.tree / "scripts/build-in-container.sh"
    repo = host.tree / "out/repo"
    repo.mkdir(parents=True)

    def call(*argv: str, **extra: str) -> subprocess.CompletedProcess:
        (host.stub / "docker.args").unlink(missing_ok=True)
        return subprocess.run(["bash", str(script), *argv], env={**env, **extra}, capture_output=True, text=True, check=False)

    r = call(BOMBADIL_PREBUILT_REPO=str(repo))
    assert r.returncode == 0, r.stderr
    args = host.calls("docker.args")
    assert "BOMBADIL_PREBUILT_REPO=/src/out/repo" in args and "build-iso.sh" in "\n".join(args)
    assert not [a for a in args if "bombadil-gnupg" in a or a.startswith("BOMBADIL_GNUPGHOME")]

    keyring = tmp_path / "gnupg"
    keyring.mkdir()
    r = call(BOMBADIL_PREBUILT_REPO=str(repo), BOMBADIL_GNUPGHOME=str(keyring))
    assert r.returncode == 2 and "built with no key" in r.stderr
    r = call("package", BOMBADIL_PREBUILT_REPO=str(repo))
    assert r.returncode == 2 and "for the image build" in r.stderr
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    r = call(BOMBADIL_PREBUILT_REPO=str(elsewhere))
    assert r.returncode == 2 and "out/" in r.stderr
    r = call(BOMBADIL_PREBUILT_REPO=str(tmp_path / "missing"))
    assert r.returncode == 2 and "is not a folder" in r.stderr


def test_the_host_script_names_the_new_mode_and_the_reuse_switch_in_its_header():
    header = TEST_VM.read_text().split("set -euo pipefail")[0]
    assert (
        "MODE=update scripts/test-vm.sh" in header and "REUSE_DISK=1" in header and "127.0.0.1:8123" in header
    )
    # The server ends with the script, and the VM does too: one trap, not one per VM.
    text = TEST_VM.read_text()
    assert text.count("trap ") == 1 and "trap cleanup EXIT" in text
    assert "BOMBADIL_DEV_SERVER=1" in header
    assert 'python3 -m http.server 8123 --bind 127.0.0.1 --directory "$root/out/repo"' in text
    assert text.index("need_entries()") < text.index('disk="$out/disk.qcow2"')


# -- scripts/wsl-vm.sh --------------------------------------------------------


def command_of(function: str, word: str) -> str:
    """The shell command in FUNCTION that runs WORD, with its backslash continuations joined into one line."""
    joined = function.replace("\\\n", " ")
    found = [ln for ln in joined.splitlines() if word in ln and not ln.lstrip().startswith("#")]
    assert len(found) == 1, (word, found)
    return found[0]


def test_wsl_vm_builds_serves_and_refreshes_the_way_the_laptop_flow_is_documented():
    text = WSL_VM.read_text()
    header = text.split("set -euo pipefail")[0]
    for word in ("update", "refresh", "reinstall", "live", "build", "stop"):
        assert f"wsl-vm.sh {word}" in header, word
    # Usage prints the whole header.
    last = int(re.search(r"sed -n '2,(\d+)p' \"\$0\"", text).group(1))
    lines = text.splitlines()
    assert lines[last - 1].startswith("#") and not lines[last].startswith("#"), (
        last,
        lines[last - 1],
        lines[last],
    )
    # setup() and the ISO's key.
    assert re.search(r"local pkgs=\([^)]*\bfakeroot binutils\)", text)
    key = re.search(r"^iso_key\(\) \{.*\}$", text, re.M).group(0)
    assert (
        "HEAD:packaging" in key
        and "HEAD:scripts/build-package.sh" in key
        and "HEAD:scripts/build-iso.sh" in key
    )
    # update: refuses a disk from before packages, builds with build-package.sh into out/repo and serves it on
    # the loopback.
    update = text[text.index("\nupdate() {") : text.index("\n}\n", text.index("\nupdate() {"))]
    assert '[[ -f "$out/.installed-packaged" ]] ||' in update
    for want in (
        "SOURCE_DATE_EPOCH=$(git log -1 --format=%ct)",
        "BOMBADIL_COMMIT=$(git rev-parse --short HEAD)",
        "BOMBADIL_PKGREL=$(date +%s)",
        'scripts/build-package.sh "$out/repo"',
        'python3 -m http.server 8123 --bind 127.0.0.1 --directory "$out/repo"',
        "trap 'kill",
        "run --installed",
        'say "update" to the agent',
    ):
        assert want in update, want
    # The package carries the host of the VM (10.0.2.2:8123) in its repository file, like the ISO the disk was installed
    # from: an update without the line would drop it from the disk.
    assert "BOMBADIL_DEV_SERVER=1" in command_of(update, "scripts/build-package.sh")
    build = text[text.index("\nbuild() {") : text.index("\n}\n", text.index("\nbuild() {"))]
    iso_build = command_of(build, "scripts/build-iso.sh")
    assert "BOMBADIL_TEST_ENTRIES=1" in iso_build and "BOMBADIL_DEV_SERVER=1" in iso_build
    # install and refresh write the marker, update reads it.
    install = text[text.index("\ninstall() {") : text.index("\n}\n", text.index("\ninstall() {"))]
    refresh = text[text.index("\nrefresh() {") : text.index("\n}\n", text.index("\nrefresh() {"))]
    assert ".installed-packaged" in install and ".installed-packaged" in refresh
    assert 'rm -f "$out/.installed" "$out/.installed-packaged"' in install
    # refresh is the installer's own: a qemu-img restore point, the ISO, bombadil-install --refresh, poweroff.
    assert "qemu-img snapshot -c" in refresh and "\n  build\n" in refresh
    assert "bombadil-install --refresh /dev/vda --yes" in refresh and "poweroff" in refresh
    assert (
        refresh.index("qemu-img snapshot -c") < refresh.index("\n  build\n") < refresh.index("serial_session")
    )
    assert "vm-tools" not in refresh and "serialpump" not in refresh
    assert "  refresh) refresh; run --installed ;;" in text and "  update) update ;;" in text


def test_the_isos_key_names_every_script_that_the_iso_build_runs():
    # A commit that changes a script the ISO build runs must not reuse the last ISO. The scripts are the ones build-iso.sh
    # (and build-package.sh, which it runs) call from scripts/, in folders of it too, comments left out.
    key = re.search(r"^iso_key\(\) \{.*\}$", WSL_VM.read_text(), re.MULTILINE).group(0)
    keyed = set(re.findall(r"\bHEAD:([\w./-]+)", key))
    called = {"scripts/build-iso.sh"}
    for script in (BUILD_ISO, ROOT / "scripts/build-package.sh"):
        code = [ln for ln in script.read_text().splitlines() if not ln.lstrip().startswith("#")]
        called |= set(re.findall(r"\$root/(scripts/[\w./-]+\.sh)\b", "\n".join(code)))
    assert {
        "scripts/build-package.sh",
        "scripts/driver-sets.sh",
        "scripts/pacman-conf-with-repo.sh",
        "scripts/release/dev-key.sh",
        "scripts/release/verify-repo.sh",
    } <= called, called
    # A name in the key covers what is under it: scripts/release is the folder of the signing scripts.
    uncovered = {c for c in called if not any(c == k or c.startswith(k + "/") for k in keyed)}
    assert uncovered == set(), sorted(uncovered)


def test_the_isos_key_covers_what_the_two_packages_and_their_signing_are_made_from():
    key = re.search(r"^iso_key\(\) \{.*\}$", WSL_VM.read_text(), re.MULTILINE).group(0)
    keyed = set(re.findall(r"\bHEAD:([\w./-]+)", key))
    for path in (
        "bin",
        "src",
        "shell",
        "share",
        "iso",
        "install",
        "scripts/build-package.sh",
        "scripts/build-iso.sh",
        "scripts/driver-sets.sh",
        "scripts/pacman-conf-with-repo.sh",
        "scripts/release/make-signing-key.sh",
        "scripts/release/dev-key.sh",
        "scripts/release/verify-repo.sh",
        "packaging/bombadil/PKGBUILD",
        "packaging/bombadil-keyring/PKGBUILD",
        "packaging/bombadil-keyring/bombadil-keyring.install",
        "packaging/bombadil-keyring/revoked",
    ):
        assert (ROOT / path).exists(), path
        assert any(path == k or path.startswith(k + "/") for k in keyed), path


def wsl_function(name: str) -> str:
    """One function of scripts/wsl-vm.sh as written: a one-liner, or up to the closing brace in the first column."""
    lines = WSL_VM.read_text().splitlines()
    for i, line in enumerate(lines):
        if not line.startswith(f"{name}() {{"):
            continue
        if line.rstrip().endswith("}"):
            return line + "\n"
        end = lines.index("}", i)
        return "\n".join(lines[i : end + 1]) + "\n"
    raise AssertionError(f"no function {name} in scripts/wsl-vm.sh")


STUB_DEV_KEY = r"""#!/usr/bin/env bash
# Stands in for scripts/release/dev-key.sh: makes DIR/fingerprint once, and prints it.
mkdir -p "$1"
[[ -s "$1/fingerprint" ]] || head -c 20 /dev/urandom | od -An -tx1 | tr -d ' \n' | tr a-f A-F > "$1/fingerprint"
cat "$1/fingerprint"
"""
STUB_BUILD_ISO = r"""#!/usr/bin/env bash
# Stands in for scripts/build-iso.sh: says what it was given, and whether the key was there already.
[[ -s "${BOMBADIL_DEV_KEY_DIR:-/none}/fingerprint" ]] && present=yes || present=no
echo "key_dir=${BOMBADIL_DEV_KEY_DIR:-} key_present=$present test_entries=${BOMBADIL_TEST_ENTRIES:-} dev_server=${BOMBADIL_DEV_SERVER:-}" >> "$STUB/build-iso.calls"
mkdir -p out; touch out/bombadil-2026.01.02-x86_64.iso
"""
STUB_BUILD_PACKAGE = r"""#!/usr/bin/env bash
echo "repo=$1 key_dir=${BOMBADIL_DEV_KEY_DIR:-} dev_server=${BOMBADIL_DEV_SERVER:-}" >> "$STUB/build-package.calls"
"""


class WslTree:
    """A git checkout with the paths scripts/wsl-vm.sh keys the ISO on, stand-ins for the scripts the builds run and an out/."""

    def __init__(self, tmp_path: Path):
        self.root = tmp_path
        self.tree = tmp_path / "tree"
        self.out = self.tree / "out"
        self.signing = self.out / "dev-signing"
        self.stub = tmp_path / "stub"
        self.stub.mkdir()
        for path in (
            "bin/agentd",
            "src/bombadil/x.py",
            "shell/Bar.qml",
            "share/a",
            "iso/packages.x86_64",
            "install/carry.list",
            "packaging/bombadil/PKGBUILD",
            "packaging/bombadil-keyring/PKGBUILD",
            "packaging/bombadil-keyring/revoked",
            "scripts/build-package.sh",
            "scripts/driver-sets.sh",
            "scripts/pacman-conf-with-repo.sh",
            "scripts/release/verify-repo.sh",
            "docs/page.md",
        ):
            self.write(path, "first\n")
        self.write("scripts/build-iso.sh", STUB_BUILD_ISO)
        self.write("scripts/release/dev-key.sh", STUB_DEV_KEY, executable=True)
        (self.tree / "scripts/build-iso.sh").chmod(0o755)
        self.git("init", "-q")
        self.commit("first")

    def write(self, path: str, text: str, *, executable: bool = False):
        f = self.tree / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        if executable:
            f.chmod(0o755)

    def git(self, *args: str) -> str:
        r = subprocess.run(
            ["git", "-C", str(self.tree), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return r.stdout

    def commit(self, message: str):
        self.git("add", "-A", ":!out")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def run(self, functions: list[str], call: str, *, replace: dict[str, str] | None = None):
        """The named functions of wsl-vm.sh, then CALL, in bash set as the script sets it, with the script's own variables."""
        body = "".join(wsl_function(n) for n in functions)
        for old, new in (replace or {}).items():
            assert old in body, old
            body = body.replace(old, new)
        script = f"""set -euo pipefail
tree={self.tree}; out=$tree/out; vm=$out/vm; disk=$out/bombadil.qcow2; signing=$out/dev-signing
export BOMBADIL_DEV_KEY_DIR="$signing" STUB={self.stub}
{body}
{call}
"""
        return subprocess.run(
            ["bash", "-c", script], capture_output=True, text=True, env=dict(os.environ), check=False
        )

    def builds(self) -> list[str]:
        f = self.stub / "build-iso.calls"
        return f.read_text().splitlines() if f.exists() else []

    def build(self):
        return self.run(
            ["iso_key", "dev_key", "build"],
            "build",
            replace={"/var/tmp/bombadil-work": str(self.root / "work")},
        )


def test_the_iso_is_built_after_the_key_with_the_key_folder_and_reused_only_while_both_are_the_same(tmp_path):
    t = WslTree(tmp_path)
    r = t.build()
    assert r.returncode == 0, r.stdout + r.stderr
    fpr = (t.signing / "fingerprint").read_text().strip()
    # The key was made before the image, in out/dev-signing, which the build is told (BOMBADIL_DEV_KEY_DIR) as the one place,
    # and the image is a test one that lists the host of the VM.
    assert t.builds() == [f"key_dir={t.signing} key_present=yes test_entries=1 dev_server=1"]
    assert f"signed with the development key {fpr}" in r.stdout
    assert (t.out / ".iso-signing").read_text().strip() == fpr and (t.out / ".iso-key").is_file()
    # Nothing changed: the ISO is reused.
    assert t.build().returncode == 0 and len(t.builds()) == 1
    # A commit that touches only a page of the docs: reused. One that touches what the image or the signing is made of: not.
    t.write("docs/page.md", "second\n")
    t.commit("docs")
    assert t.build().returncode == 0 and len(t.builds()) == 1
    for n, path in enumerate(
        (
            "scripts/release/dev-key.sh",
            "scripts/release/verify-repo.sh",
            "scripts/build-package.sh",
            "packaging/bombadil-keyring/PKGBUILD",
            "packaging/bombadil-keyring/revoked",
            "packaging/bombadil/PKGBUILD",
            "scripts/build-iso.sh",
            "scripts/driver-sets.sh",
            "scripts/pacman-conf-with-repo.sh",
        ),
        start=2,
    ):
        if path == "scripts/release/dev-key.sh":
            t.write(path, STUB_DEV_KEY + f"# change {n}\n", executable=True)
        elif path == "scripts/build-iso.sh":
            t.write(path, STUB_BUILD_ISO + f"# change {n}\n")
            (t.tree / path).chmod(0o755)
        else:
            t.write(path, f"change {n}\n")
        t.commit(path)
        assert t.build().returncode == 0 and len(t.builds()) == n, path
    assert (t.signing / "fingerprint").read_text().strip() == fpr  # the key stayed through all of that


def test_a_key_folder_that_was_removed_makes_a_new_key_and_the_iso_built_with_the_old_one_is_built_again(
    tmp_path,
):
    t = WslTree(tmp_path)
    assert t.build().returncode == 0
    first = (t.signing / "fingerprint").read_text().strip()
    shutil.rmtree(t.signing)
    assert t.build().returncode == 0
    second = (t.signing / "fingerprint").read_text().strip()
    assert second != first and len(t.builds()) == 2
    assert (t.out / ".iso-signing").read_text().strip() == second
    # An ISO from before the key was recorded has no .iso-signing: it is built again too.
    (t.out / ".iso-signing").unlink()
    assert t.build().returncode == 0 and len(t.builds()) == 3


def signing_problem_in(t: WslTree) -> subprocess.CompletedProcess:
    return t.run(["signing_problem"], "signing_problem")


def test_the_update_says_in_one_line_why_a_disk_would_refuse_it(tmp_path):
    t = WslTree(tmp_path)
    t.out.mkdir(exist_ok=True)
    key = "A" * 40
    # A disk installed before the repository was signed has no record of a key.
    r = signing_problem_in(t)
    assert r.returncode == 0 and r.stdout.count("\n") == 1 and "before the repository was signed" in r.stdout
    assert "'refresh'" in r.stdout
    # The disk trusts a key, and the folder that holds it was removed since: said so, and the disk's key is named.
    (t.out / ".installed-signing").write_text(key + "\n")
    r = signing_problem_in(t)
    assert r.stdout.count("\n") == 1 and "removed" in r.stdout and key in r.stdout and "'refresh'" in r.stdout
    # The folder is there with another key.
    t.signing.mkdir()
    (t.signing / "fingerprint").write_text("B" * 40 + "\n")
    r = signing_problem_in(t)
    assert r.stdout.count("\n") == 1 and "B" * 40 in r.stdout and key in r.stdout and "'refresh'" in r.stdout
    # The same key: nothing to say.
    (t.signing / "fingerprint").write_text(key + "\n")
    r = signing_problem_in(t)
    assert r.returncode == 0 and r.stdout == ""


def update_in(t: WslTree) -> subprocess.CompletedProcess:
    """update() of wsl-vm.sh on an installed disk (stand-ins for the VM, the web server and the window)."""
    t.write("scripts/build-package.sh", STUB_BUILD_PACKAGE, executable=True)
    t.commit("stand-in")
    t.out.mkdir(exist_ok=True)
    for name in (".installed", ".installed-packaged", "bombadil.qcow2"):
        (t.out / name).write_text("x\n")
    return t.run(
        ["iso_key", "signing_problem", "update"],
        'vm_running() { return 1; }\nrun() { echo "run $*"; }\npython3() { sleep 3; }\nupdate',
        replace={"/var/tmp/bombadil-pkg-work": str(t.root / "pkgwork")},
    )


def test_update_signs_with_the_disks_key_or_stops_before_it_builds(tmp_path):
    t = WslTree(tmp_path)
    key = "C" * 40
    t.signing.mkdir(parents=True)
    (t.signing / "fingerprint").write_text(key + "\n")
    # The disk's image was built with the key in the folder: the package is built with BOMBADIL_DEV_KEY_DIR at that folder,
    # as a package for a test VM, and served.
    (t.out).mkdir(exist_ok=True)
    (t.out / ".installed-signing").write_text(key + "\n")
    r = update_in(t)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"signed with the development key {key}" in r.stdout and "run --installed" in r.stdout
    assert (t.stub / "build-package.calls").read_text().splitlines() == [
        f"repo={t.out}/repo key_dir={t.signing} dev_server=1"
    ]
    # The key folder was removed since: one line, exit 1, nothing built.
    (t.stub / "build-package.calls").unlink()
    shutil.rmtree(t.signing)
    r = update_in(t)
    assert (
        r.returncode == 1 and "removed" in r.stderr and "'refresh'" in r.stderr and r.stderr.count("\n") == 1
    )
    assert not (t.stub / "build-package.calls").exists() and "run" not in r.stdout
    # A disk with no record of a key (installed before the repository was signed): the same.
    t.signing.mkdir()
    (t.signing / "fingerprint").write_text(key + "\n")
    (t.out / ".installed-signing").unlink()
    r = update_in(t)
    assert r.returncode == 1 and "before the repository was signed" in r.stderr
    assert not (t.stub / "build-package.calls").exists()


def test_wsl_vm_keeps_one_development_key_for_the_image_and_for_the_packages_after_it():
    text = WSL_VM.read_text()
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    # The folder is under the checkout's out/, which a later checkout of a commit leaves, and every build here reads it from one place.
    assert 'signing="$out/dev-signing"' in code and 'export BOMBADIL_DEV_KEY_DIR="$signing"' in code
    # A release's settings in the shell do not sign a VM's builds.
    unset = re.search(r"^unset (.*)$", code, re.MULTILINE).group(1).split()
    assert {"BOMBADIL_RELEASE", "BOMBADIL_SIGN_KEY", "BOMBADIL_GNUPGHOME", "BOMBADIL_KEYRING_ASC"} <= set(
        unset
    )
    # The key is made before the image is built, and the image's key is written down when it has been.
    build = text[text.index("\nbuild() {") : text.index("\n}\n", text.index("\nbuild() {"))]
    assert (
        build.index("fpr=$(dev_key)")
        < build.index("scripts/build-iso.sh")
        < build.index('echo "$fpr" > "$out/.iso-signing"')
    )
    assert '"$(cat "$out/.iso-signing" 2>/dev/null)" == "$fpr"' in build
    # Install and refresh record the key of the image they put on the disk; install forgets the old one first.
    install = text[text.index("\ninstall() {") : text.index("\n}\n", text.index("\ninstall() {"))]
    refresh = text[text.index("\nrefresh() {") : text.index("\n}\n", text.index("\nrefresh() {"))]
    assert 'rm -f "$out/.installed" "$out/.installed-packaged" "$out/.installed-signing"' in install
    for fn in (install, refresh):
        assert 'cp "$out/.iso-signing" "$out/.installed-signing"' in fn
    # update checks before it builds, and says it signs with the key.
    update = text[text.index("\nupdate() {") : text.index("\n}\n", text.index("\nupdate() {"))]
    assert update.index("signing_problem") < update.index("scripts/build-package.sh")
    assert 'signed with the development key $(cat "$signing/fingerprint")' in update
    # A plain start tells a person whose disk cannot take the update.
    assert 'elif [[ -n "$(signing_problem)" ]]; then' in text
    # No comment still says the old thing.
    assert "trusted without a signature" not in text and "TrustAll" not in text
    header = text.split("set -euo pipefail")[0]
    assert "out/dev-signing" in header and "refresh" in header


def test_the_installs_monitor_pin_is_a_line_of_the_persons_under_the_stub():
    text = WSL_VM.read_text()
    install = text[text.index("\ninstall() {") : text.index("\n}\n", text.index("\ninstall() {"))]
    assert 'hl.monitor({ output = \\"Virtual-1\\", mode = \\"$RES@60\\"' in install
    assert ">> /mnt/home/user/.config/hypr/hyprland.lua" in install
    assert "BOMBADIL_INSTALL_LEAVE_MOUNTED=1" in install and "umount -R /mnt" in install
    # The pin goes after the install, never into the package's part.
    assert install.index("bombadil-install /dev/vda --yes") < install.index(
        ">> /mnt/home/user/.config/hypr/hyprland.lua"
    )
    # The refresh does not touch the home folder's file: the kept home still has the line.
    refresh = text[text.index("\nrefresh() {") : text.index("\n}\n", text.index("\nrefresh() {"))]
    assert "hyprland.lua" not in refresh


def test_the_typed_line_of_the_serial_session_cannot_match_the_log_it_waits_on():
    text = WSL_VM.read_text()
    assert "INSTALL-''DONE" in text and text.count("INSTALL-''DONE") == 2  # install and refresh
    assert 'grep -aq "INSTALL-DONE" "$log"' in text


def test_wsl_vm_does_not_name_the_retired_updater_nor_the_local_bin():
    text = WSL_VM.read_text()
    assert (
        RETIRED not in text
        and "/usr/local/bin" not in text
        and "vmlogin" not in text
        and "serialpump" not in text
    )


# -- scripts/vm-tools ---------------------------------------------------------


def test_the_retired_updater_is_gone_and_the_readme_lists_only_tools_that_exist():
    assert not (VM_TOOLS / RETIRED).exists()
    readme = (VM_TOOLS / "README.md").read_text()
    table = [ln for ln in readme.splitlines() if ln.startswith("| `")]
    assert table
    for row in table:
        for cell in re.findall(r"`([^`]+)`", row.split("|")[1]):
            assert (VM_TOOLS / cell.split()[0]).is_file(), cell
    for tool in VM_TOOLS.iterdir():
        if tool.is_file() and tool.suffix == "" and os.access(tool, os.X_OK):
            body = tool.read_text(errors="replace")
            assert RETIRED not in body, tool.name


def test_the_readme_describes_the_launcher_commands_as_they_are_now():
    readme = " ".join((VM_TOOLS / "README.md").read_text().split())  # one line: the file wraps its text
    assert "`update`" in readme and "127.0.0.1:8123" in readme and "`refresh`" in readme
    assert "installer's own refresh" in readme and "in place" not in readme
    assert "/usr/local/bin" not in readme and "iso/airootfs/usr" not in readme


def test_no_file_in_the_repo_names_the_retired_updater():
    files = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "-z"],
        capture_output=True,
        check=True,
    ).stdout.split(b"\0")
    found = []
    for name in files:
        path = ROOT / name.decode()
        if name and path.is_file() and RETIRED.encode() in path.read_bytes():
            found.append(name.decode())
    assert found == []


# -- nothing that runs or is shipped still says the repository is unsigned ---------------------------------------


UNSIGNED_WORDS = ("trusted without a signature", "Optional TrustAll")
# The one place that writes "SigLevel = Never": the pacman.conf mkarchiso reads while the image is built, whose repository is a
# directory the same build has just made and verified (scripts/build-package.sh runs scripts/release/verify-repo.sh on it), and
# whose key is a development key that the build container's pacman keyring has never heard of. The image's own file
# (packaging/bombadil/root/etc/pacman.d/bombadil.conf) requires the signature.
BUILD_TIME_ONLY = ROOT / "scripts/pacman-conf-with-repo.sh"


def text_files_under(*folders: str) -> list[Path]:
    found = []
    for folder in folders:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.stat().st_size < 2_000_000:
                found.append(path)
    return found


def test_no_script_or_packaged_file_says_the_repository_is_trusted_unsigned():
    said = {}
    for path in text_files_under("scripts", "packaging", "iso"):
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        for words in UNSIGNED_WORDS:
            if words in text:
                said.setdefault(path.relative_to(ROOT).as_posix(), []).append(words)
    assert said == {}


def test_the_build_time_pacman_conf_is_the_only_place_that_skips_the_signature():
    # It is read by mkarchiso on the build machine and never reaches the image: the build removes nothing, it just never copies it.
    text = BUILD_TIME_ONLY.read_text()
    assert 'print "SigLevel = Never"' in text
    assert "/etc/pacman.d" not in text.split("awk", 1)[0]
    found = []
    for path in text_files_under("scripts", "packaging", "iso"):
        try:
            if "SigLevel = Never" in path.read_text():
                found.append(path.relative_to(ROOT).as_posix())
        except UnicodeDecodeError:
            continue
    assert found == [BUILD_TIME_ONLY.relative_to(ROOT).as_posix()]
    conf = (PAYLOAD / "etc/pacman.d/bombadil.conf").read_text()
    assert (
        "SigLevel = Required DatabaseRequired" in conf and "Optional" not in conf and "TrustAll" not in conf
    )