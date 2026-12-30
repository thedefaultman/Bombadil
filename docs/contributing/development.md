# Developing and testing Bombadil

> **Status:** Shipped
> **Code:** `pyproject.toml`, `tests/`, `docs/tools/check_docs.py`, `scripts/dev-session.sh`, `scripts/run-vm.sh`, `scripts/test-vm.sh`, `scripts/wsl-vm.sh`, `scripts/driver-sets.sh`, `scripts/vm-tools/`, `scripts/build-package.sh`, `scripts/release/`, `tests/repo/`, `.github/workflows/`, `packaging/bombadil/root/usr/bin/bombadil-smoke`, `src/bombadil/providers.py`, `src/bombadil/config.py`
> **Design:** the commands under [Try it](../../README.md#try-it) in the README are the intent; there is no brief for the test layers. `scripts/test-vm.sh` has seven modes: `live`, `install`, `install-encrypted`, `refresh`, `update`, `recover` and `installed`; `update` installs, serves a newer package to the VM, updates it there and undoes the update ([what `update` does](vm-testing.md#what-update-does)), and `recover` installs, breaks the installed desktop and watches GRUB go back ([what `recover` does](vm-testing.md#what-recover-does); see also [the installed OS](../architecture/installed-os.md) and [the installed-OS brief](../design/installed-os-brief.md)); running the VM smoke test from a coding session is designed, not built, in [the developer brief](../design/dev-brief.md)
> **Verified:** 2026-12-25 against the branch of the pull request that adds the day and the calendar copy, for what that change touches: the test counts of the files it adds or changes, the files that need `httpx` or PySide6, the rows on the day in the table of tests, the map and the variables, the list of tools, and the `file:line` anchors. The same day, after `main` at `5996b9b` (promises, watchers and Autopilot) was merged into that branch and the line before a meeting was added: the counts were taken again, the rows on both were written, and every `file:line` anchor was read again. The same day once more, after `main` at `169135e` (the self-improvement loop) was merged in: the counts per file and in all, the files that skip without PySide6 or do not collect without `httpx` and `mcp`, the list of tools, what the page says of the loop, the sections and the hooks of the desktop test, and the modes of `scripts/test-vm.sh`, each counted or read in the code; no test was run for that. And once more after `main` at `5dc22c0` (routines and "hold everything") was merged in and the last fixes of the day were made: the counts per file and in all, with and without PySide6, the list of tools, the rows and variables that name routines, and the sections of the desktop test; no test was run for that either. Before that: 2026-11-12 against `main` at `7d37bc5`, for what changed since `24c836c`: the test counts and lists, counted by script; the ruff figures; the five modes of `scripts/test-vm.sh` and the smoke's modes, boot entries and idle check; the desktop test's image name and idle watch; `scripts/wsl-vm.sh`, the in-place updater that has since been removed, and the VM tools' note on GRUB; the stone's file and its knock; the Super and Alt+Space keys; and every `file:line` anchor on the page, each read again at that commit. Before that, 2026-11-09 against `main` at `ca7f80a`, for the test counts and lists, the ruff figures, the desktop test, the smoke, the repository map, the variables, the state folders and everything about coding sessions and the Away card. The sections on the VM tools, the btrfs kernel VM and the tests of Mail are as checked on 2026-11-08 at `7176e55`. The package change of 2026-11-13 added `tests/test_packaging.py`, `tests/test_homefix.py`, `tests/test_version.py` and `tests/test_vm_harness.py` and moved the files the ISO tests read: the counts above were taken before it and do not include those files, and the paths and lines it moved were carried over by reading, not counted again. On 2026-12-25 the parts that the change for laptops touches were read against the code: the new test files, the tables that name a test file or a variable for a change, the section on the ISO smoke, the repository map and the smoke recipe. On 2026-12-25 the signing and release variables, the repository map's rows for the keyring, `scripts/release/`, the workflows and `tests/repo/`, the CI statements, the `update` modes of `scripts/test-vm.sh` and `scripts/wsl-vm.sh`, and the page's six line references (three into `agentd.py` and `watch.py`, and three into test files in the notes on flaky tests) were read again against this branch; the references were opened and compared with the lines they name, and one test-file line had moved and was corrected. Nothing was run or booted. The paragraphs under the title say what was run and what was only read. The way back after a failed start and the recovery key card were added on 2026-12-25, checked by reading the code and running the tests; no VM run of `MODE=recover` was complete when this was written. What the browser hands add was added on 2026-12-25 and checked against the code at `71726f3`, on the hands' branch before it came to `main`, and its counts were taken again at `9635d26` On 2026-12-25 the lines on the model, the effort and the config keys were changed and checked against the change that adds the choice.

This page is for someone who has cloned the repository and wants to run Bombadil from the checkout,
change it, and prove the change. It covers setting up, the six layers of testing from a file check that
takes seconds to a booted image, the tests of Mail (a Python suite, a JavaScript suite for the
Thunderbird add-on, and tests that need a real Thunderbird), a development session against a checkout
with the fake provider, the tools that drive an installed VM without a window (how to get that disk, and
how to measure the screen from outside), the btrfs kernel VM, a map of the repository, the conventions
the code and configuration show, and where the test for each kind of change goes. The VM smoke test in
detail, with its host side and its serial protocol, is in [vm-testing.md](vm-testing.md). How to write the
documentation for a change is in [documenting.md](documenting.md). How each piece works is in
[ARCHITECTURE.md](../ARCHITECTURE.md) and the pages it links.

On 2026-11-08 the Python and JavaScript layers were run, one file at a time, in a plain Linux container
(Ubuntu 24.04 userland, Python 3.13.18, pytest 9.2.0, pytest-asyncio 1.4.1, Node 22.23.4, 4 CPUs, no
display, no systemd, no `/dev/kvm`, no QEMU, no Dovecot, no Thunderbird, no PySide6, and a Docker client
with no daemon). The QML layers need PySide6, which that container lacked, so their tests were read and
not run. The desktop test, the ISO smoke, the VM tools, the measuring tools, the btrfs kernel VM and the
tests that need a real Thunderbird need software the container did not have, so their scripts were
parsed (`bash -n`, a Python parse) but not run. The page says which is which.

The change between `7176e55` and `9d5c729` (the smoke's picture checks, a picture beside a window, and
`BOMBADIL_BUDGET_SCALE`) was added on 2026-11-09, and so were the three pieces of work that `main` gained
after it, up to `ca7f80a`: coding sessions, the Away card and the limit-code fix. The tests were counted
again on 2026-11-09 in the same kind of container (Python 3.13.18, pytest 9.2.0, pytest-asyncio 1.4.1, no
PySide6). These files need no PySide6, were run one at a time and passed: `tests/test_dev.py` (25 tests),
`tests/test_away.py` (75), `tests/test_agentd_away.py` (11), `tests/test_limit.py` (51) and, for the earlier
change, `tests/test_iso_profile.py`, `tests/test_sysmap.py`, `tests/test_mcp_server.py` and
`tests/test_rest.py`. Read and not run, because
they need PySide6, Docker or a VM: `tests/test_sessions_qml.py`, the tests added to `tests/test_desk_qml.py`,
the desktop test and the smoke, with its coding-sessions block. The parts of the page that none of this
touches are as they were checked on 2026-11-08.

The change between `ca7f80a` and `f0485c2` was added on 2026-11-09: the voice (the name and voice card, the
welcome line and the goodbye), Tips, reduced motion, the smoke's checks of the name and voice card, the first
section of the desktop test, and the installer carrying the desk's places and what Tips has taught. The tests
were counted in a container with Python 3.13.18 and pytest 9.1.1, with no PySide6 and no pytest-asyncio. A
stand-in for the `pytest_asyncio` import that three Mail test files make let every file be collected; the same
method gave the 3636 tests of `ca7f80a`. These files were run one at a time and passed: `tests/test_iso_profile.py`
(34 tests), `tests/test_dev.py` (26), `tests/test_theme.py` (56), `tests/test_greet.py` (200),
`tests/test_persona.py` (176), `tests/test_greet_sources.py` (94), `tests/test_voice_narrate.py` (123),
`tests/test_voice_providers.py` (49), `tests/test_voice_watch.py` (6) and `tests/test_tips.py` (179 passed and 1
skipped, for want of the Inter font); in `tests/test_voice_launcher.py` 27 of 29 passed, and the other two are
async tests that need the plugin. Collected and not run, for want of the plugin or of PySide6:
`tests/test_voice.py` (97), `tests/test_agentd_tips.py` (65) and `tests/test_motion.py` (29, collected with Qt
stood in for). In `tests/test_welcome_qml.py` and `tests/test_persona_card_qml.py` the 3 tests of each that need
no Qt passed and the other 36 and 26 skipped. The added lines of the smoke and the changes to the desktop test
were read, and the scripts parse; neither was run.

The change between `f0485c2` and `24c836c` was added on 2026-11-09, and nothing else on the page was read again:
messages and connections (the connection service and the browser service, proposals and the press, three
kinds of card, the bar's own notification server in place of `mako`, and five tools for the agent). The tests
were counted in a container with Python 3.13.18, pytest 9.2.0 and pytest-asyncio 1.4.1, with no PySide6.
`pytest --collect-only -q` collected 5695 tests in 94 of the 114 `test_*.py` files and ended with two collection
errors, for want of `httpx` and `httpx2`; with `httpx` 0.28.1 and `mcp` 2.3.0 (which brings `httpx2`) from the
Python package index it collected 5960 in 96. These files were run one at a time, with those two packages
installed, and passed: `tests/test_iso_profile.py` (46 tests), `tests/test_connect_store.py` (22),
`tests/test_connect_client.py` (17), `tests/test_connect_service.py` (104), `tests/test_connect_slack.py` (165),
`tests/test_connect_mcp.py` (100), `tests/test_connect_tools.py` (104), `tests/test_connect_watch.py` (91),
`tests/test_connect_e2e.py` (6), `tests/test_agentd_connect.py` (74), `tests/test_proposals.py` (67),
`tests/test_outbox.py` (103), `tests/test_cards.py` (81), `tests/test_cardmake.py` (33),
`tests/test_plaintext.py` (48), `tests/test_ws.py` (9), `tests/test_notifications.py` (48),
`tests/test_launcher.py` (382), `tests/test_narrate.py` (252), `tests/test_procs.py` (14),
`tests/test_apps.py` (14), `tests/test_cardtools.py` (15) and `tests/test_mcp_server.py` (46, with the warning
described under [Run the tests](#run-the-tests)). `tests/test_browserd.py` (75) and `tests/test_slack_setup.py`
(76) passed against a real headless Chrome that the container had, and none was skipped. Read and not run,
because they need PySide6, Docker or a VM: `tests/test_connect_cards_qml.py` (66 test functions), the tests added
to `tests/test_pill_qml.py` and `tests/test_notice_qml.py`, the desktop test with its section on connections and
the smoke with its connection checks. `tests/desktop/driver.py` and `tests/desktop/fake_api.py` parse, and
`fake_api.py` was started on its own and answered a streamed request for the prompt `answer priya` with the
`messages_unread` call and, after its result, the `propose` call. `scripts/dev-session.sh` was not run: the test
in `tests/test_iso_profile.py` that reads it runs `bash -n` on it and checks the order in which it starts what it
starts. The ruff figures were counted again, with ruff 0.15.20 and 0.16.9.

The change between `24c836c` and `7d37bc5` was added on 2026-11-12, and the sections it touches were read again: keeping a widget on the desk and the Widgets card, the Tips app with its scenes and its card, the installed OS (an encrypted or plain btrfs layout, a guided install, a refresh that keeps the home folder, `bombadil remote`, `bombadil snapshot` and the GRUB screen), the idle cost of the desktop, and the pill's keys as global shortcuts. The tests were counted in a container with Python 3.13.18, pytest 9.2.0 and pytest-asyncio 1.4.1, with no PySide6, no Docker daemon, no QEMU and no `shellcheck`. `pytest --collect-only -q` collected 6482 tests in 103 of the 130 `test_*.py` files and ended with two collection errors, for want of `httpx`; with `httpx` and `mcp` installed it collected 6747 in 105, and `--ignore` for the two files collected the same 6482 with no error. These files were run one at a time and passed: `tests/test_installplan.py` (50 tests), `tests/test_remote.py` (39), `tests/test_installer.py` (114 passed and 3 skipped, for want of `shellcheck`), `tests/test_iso_profile.py` (51), `tests/test_boot_console.py` (8), `tests/test_tips.py` (183 passed and 89 skipped), `tests/test_tip_scene.py` (84), `tests/test_agentd_tips.py` (74), `tests/test_theme.py` (81), `tests/test_hypr.py` (33), `tests/test_desk.py` (214), `tests/test_desk_keep.py` (96), `tests/test_launcher_keep.py` (70), `tests/test_launcher.py` (431), `tests/test_browser.py` (12), `tests/test_apps.py` (15), `tests/test_signin.py` (21), `tests/test_mcp_server.py` (48, with the warning described under [Run the tests](#run-the-tests)), `tests/test_rest.py` (47) and `tests/test_dev.py` (26). The files that skip some of their tests were run as well: `tests/test_appkit_reload.py` (5 passed and 19 skipped), `tests/test_appkit_runtime.py` (14 and 15), `tests/test_welcome_qml.py` (3 and 36), `tests/test_persona_card_qml.py` (3 and 26) and `tests/test_wallpaper.py` (7 and 7). Collected and not run: `tests/test_agentd_desk_keep.py` (15) and `tests/test_vitals_calm.py` (71). Read and not run, because they need PySide6, Docker or a VM: `tests/test_tip_scene_qml.py`, `tests/test_tip_truth.py`, `tests/test_tips_card_qml.py`, `tests/test_tips_app_backend.py`, `tests/test_tips_app_qml.py`, `tests/test_widgets_card_qml.py` and `tests/test_pill_keys_qml.py` (counted as test functions, by script), the tests added to `tests/test_pill_qml.py`, `tests/test_stone_qml.py`, `tests/test_rest_qml.py` and `tests/test_motion.py`, the desktop test with its sections on the Widgets card and on Tips, `tests/desktop/idle.py`, and the smoke with its added modes. The scripts of the desktop test, the smoke, the installer and the VM tools pass `bash -n`, and `tests/desktop/idle.py` parses; none was run. The ruff figures were counted again, with ruff 0.15.20 and 0.16.9.

The browser hands were added on 2026-12-25, on their branch before it came to `main`, and only the parts that touch them were read again: the rows and counts that name their tests, the twenty-first tip, the 39 tools, the fourth quiet scene of the idle watch, the smoke's ten checks and the repository map. `pytest --collect-only -q` (Python 3.13.18, pytest 9.1.1, PySide6 6.12.1, `httpx` and `mcp` installed) collected 10171 tests in 141 files with no error, 1656 of them in the seven files of the hands: `tests/test_leaving.py` (1307), `tests/test_browser_tools.py` (121), `tests/test_hands_chromium.py` (103), `tests/test_hands.py` (45), `tests/test_wheel_qml.py` (42), `tests/test_agentd_browser.py` (35) and `tests/test_smoke_hands.py` (3). For this page `tests/test_smoke_hands.py` ran against a real headless Chromium and `tests/test_iso_profile.py` (53) and `tests/test_vm_harness.py` (64) with it, and they passed, with 4 skipped; the other files of the hands were run by the people who wrote them. Neither the image, the desktop test nor the idle watch was run. These are the branch's own counts; with what `main` had by then there are 22 tips, 44 tools (50 with the memory tools and `calendar`) and, in `tests/test_iso_profile.py`, 60 tests.

Two rounds of fixes to the hands followed the same day, with `main` merged in. The rows and counts that name the hands' tests were set again after the second and the merges that followed, at `ac63adb`: `pytest --collect-only -q` collected 13937 tests in 191 files with no error, 2393 of them in the ten files of the hands: `tests/test_leaving.py` (1767), `tests/test_browser_tools.py` (167), `tests/test_hands_chromium.py` (105), `tests/test_hands_takeover.py` (79), `tests/test_hands_page.py` (67), `tests/test_agentd_browser.py` (65), `tests/test_hands_guard.py` (52), `tests/test_hands.py` (45), `tests/test_wheel_qml.py` (43) and `tests/test_smoke_hands.py` (3). Those that need a real Chromium were run without one, to count what skips; nothing else was run for this. Take such a count by collecting, not by adding to the old one: a parametrised test that gains a row changes it without a new function, and two branches that each add their own number to it end with a wrong one.

The day, the calendar copy, `Join` and the line before a meeting were added on 2026-12-25, with promises, watchers and Autopilot from `main`, and only what they touch was read again. The tests were counted in a container with Python 3.13.18, pytest 9.1.1, pytest-asyncio 1.5.0, PySide6 6.12.1, `httpx`, `mcp` and a headless Chromium, and with no systemd, no Hyprland and no Docker daemon. `pytest --collect-only -q` collected 9684 tests in all 143 `test_*.py` files there. Before promises and Autopilot were merged in, the 27 test files that the calendar adds or edits, the Tips tests among them, were run in one command: 2585 passed in 523 s, with none skipped and two warnings, one of them from the stand-in server of `tests/test_mcp_server.py` ([Run the tests](#run-the-tests)). In the merged tree, twelve files (the seven of the day, `test_standing`, `test_autopilot`, `test_notices`, `test_agentd_connect` and `test_mcp_server`) were run in one command at low priority while other work ran in the container: 1203 passed, one was skipped for want of `shellcheck`, and two in `tests/test_agentd_connect.py` failed because of the time the run took (see [Known gaps](#known-gaps)). That file passed when it was run alone right after (90 tests), and so did `tests/test_tips.py` (285). `tests/standing/on_systemd.py` was not run there, because the container has no systemd. The smoke and a dev session were not run with a calendar, and neither has a step for one or for Autopilot. The desktop test has a section for each since then ([The desktop test](#the-desktop-test)).

The self-improvement loop came from `main` the same day, and only what it touches was read again. In the merged tree `pytest --collect-only -q` collected 11298 tests in all 170 `test_*.py` files, with the same versions installed. With PySide6 kept from being imported it collected 9816 in 140 files, and without `httpx` and `mcp` it ended with the four collection errors named under [Run the tests](#run-the-tests). The tests were counted for this page and not run.

Routines, "hold everything" and the check for a promise made in words alone came from `main` later that day. In the tree that holds them too, with the last fixes of the day, `pytest --collect-only -q` collected 11504 tests in all 173 `test_*.py` files with the same versions installed, and 9996 in 143 files with PySide6 kept from being imported. The tests were counted for this page and not run.

Signed updates, the guide for installing and updates to watch came from `main` after that, on the same day. In the tree that holds them all, `pytest --collect-only -q` collected 11991 tests in all 177 `test_*.py` files with the same versions installed, and 10446 in 147 files with PySide6 kept from being imported. They were run there, each file on its own and four at a time: 11948 passed, 43 were skipped and none failed.

The change that puts Bombadil on laptops, with and without NVIDIA graphics, was added on 2026-12-25 ([Hardware](../architecture/hardware.md)). It adds seven test files (`tests/test_hardware.py`, `tests/test_driver_sets.py`, `tests/test_key.py`, `tests/test_level_qml.py`, `tests/test_lock.py`, `tests/test_awake.py` and `tests/test_bar_clock.py`) and `tests/fake_sys.py`, the made-up computers they share. For this page those files, the changed ones and the scripts were read, and the numbers of test functions dated 2026-12-25 were counted in the source; nothing was run. The numbers of tests that pytest collected, passed or skipped, the times and the ruff figures are still those of the dates beside them, and three tips and many tests have come since. No test on this page has run on a real laptop: they use made-up `/sys` trees, stand-ins for the programs, and a virtual machine.

That change came from `main` after them, still on the day the calendar was added, and then the start that puts itself back (below), the suite that passes on GitHub's runner, the updates on laptops, and what Bombadil knows about the person ([memory](../architecture/memory.md)). In the tree that holds them all, `pytest --collect-only -q` collected 12934 tests in all 191 `test_*.py` files with the same versions installed, and 11310 in 159 files with PySide6 kept from being imported. They were run there in the same way, each file on its own and four at a time, and 188 files passed. Two tests failed. One was from `main` and called `PillState.compose` without its new fourth argument; the other, in `tests/test_mail_app_backend.py`, did not wait for the box to be drawn on a busy machine. Both tests were corrected. Python itself stopped once in `tests/test_brain_app.py`, inside PySide6; that file passed three times when it was run again. The last four corrections to the bar and to what `agentd` counts as outside words came after that run, each with a test, and the 82 test files around them were run again: none failed. Counted together, the last run of every file has 12883 tests passed and 51 skipped

The browser hands came to `main` after them all, and after the notes. In the tree that holds everything, `pytest --collect-only -q` collected 15579 tests in all 202 `test_*.py` files with PySide6, `httpx` and `mcp` installed. They were run there, each file on its own and five at a time, with a real headless Chromium, just before the last correction and the way back after a crash (17 tests between them): 15512 passed, 49 were skipped and one failed, in `tests/test_agentd_signin.py`, because its turn lasted one second and the busy machine was slower. That turn waits for what the test does now. The files those two touch were run again: none failed.

The change that lets a start that fails put itself back, and puts the disk's recovery key on a card, was added on 2026-12-25 ([a start that fails](../architecture/recovery.md)). It adds four test files (`tests/test_recovery.py`, `tests/test_recovery_key.py`, `tests/test_recovery_card.py` and `tests/test_recovery_card_qml.py`), changes `tests/test_installer.py` and `tests/test_vm_harness.py`, and adds the mode `recover` to the smoke and to `scripts/test-vm.sh`.

## Set up

Python 3.11 or newer is required (`requires-python`, and the code uses `tomllib`). The package has no
runtime dependencies: `dependencies = []`. Use a virtual environment kept outside the checkout
(`.gitignore` lists `__pycache__/`, `*.egg-info/` and `out/`, not `.venv`).

```sh
python3 -m pip install -e '.[dev,apps]'
python3 -m pip install cryptography                # the Vault tests
python3 -m pip install httpx mcp                   # the connection drivers, and the four test files that import them
python3 -m pip install pillow numpy cairosvg       # the two wallpaper tests that draw the picture again
pytest
```

| Extra | Packages | What needs it |
|---|---|---|
| none | `dependencies = []` | `agentd`, `bombadil`, `bombadil-os-mcp`, the launcher, the card and picture code, the brain (`src/bombadil/brain/`), the connection service on its fake engine (`bin/bombadil-connect`) with its client, and the browser service (`bin/bombadil-browserd`): standard library only |
| `dev` | `pytest`, `pytest-asyncio`, `ruff`, `lupa` | the tests and the linter; `lupa` is Lua inside Python, with which `tests/test_key.py` and `tests/test_homefix.py` run Hyprland's configuration files, and their tests that need it skip without it |
| `apps` | `PySide6` | the app kit and its runtime (`bombadil-app`), the Focus window's app (`share/apps/brain/`), the Mail window's app (`share/apps/mail/`), the Tips app (`share/apps/tips/`), the Noticed window (`share/apps/noticed/`), the 32 test modules that skip as a whole without it (listed under [Run the tests](#run-the-tests)), 191 tests in five files that skip one by one, counted on 2026-11-12 (`tests/test_tips.py` 95, `tests/test_appkit_reload.py` 19, `tests/test_appkit_runtime.py` 15, `tests/test_welcome_qml.py` 36 and `tests/test_persona_card_qml.py` 26), and five pixel tests in `tests/test_wallpaper.py` |
| not declared | `cryptography` | `Vault` (`src/bombadil/appkit/native/vault.py`); 27 tests failed without it on 2026-10-01 (see below) |
| not declared | `pillow`, `numpy`, `cairosvg` | `scripts/make-wallpaper.py`, and the two tests in `tests/test_wallpaper.py` that draw the picture again; they skip without them |
| not declared | `httpx`, and `mcp` (which needs `httpx2`) | the connection service's real drivers: `src/bombadil/connect/slack.py` imports `httpx`, and `src/bombadil/connect/mcpconn.py` imports `httpx2` and `mcp`, and `src/bombadil/connect/caldriver.py` imports `httpx` when it fetches a calendar, so a connection on the real engine needs them and the fake engine needs neither. `tests/test_connect_slack.py`, `tests/test_connect_mcp.py`, `tests/test_connect_calendar.py` and `tests/test_connect_e2e.py` fail at collection without them, and a plain `pytest` then runs nothing (see [Run the tests](#run-the-tests)). The image installs `python-httpx` and `python-mcp` (`iso/packages.x86_64`) |

In `src/`, third-party imports exist in two places: under `src/bombadil/appkit/` (`PySide6`, `shiboken6`,
installed with PySide6, and `cryptography`) and in the three drivers of the connection service
(`src/bombadil/connect/slack.py` and `src/bombadil/connect/caldriver.py` import `httpx`, and
`src/bombadil/connect/mcpconn.py` imports `httpx2` and `mcp`; the service imports a driver by name only when it starts a connection of that kind). The apps the kit runs
import `PySide6` as well (`share/app-template/app.py`, `share/apps/brain/app.py`, `share/apps/mail/app.py`,
`share/apps/tips/app.py`, `share/apps/noticed/app.py`).
`scripts/make-wallpaper.py` is the one script that imports packages of its own (`pillow`, `numpy`, `cairosvg`).
The ISO installs `pyside6`, `python-cryptography`, `python-mcp` and `python-httpx` as packages
(`iso/packages.x86_64`). The editable install adds `src/` to the import path through a `.pth` file; it is
optional, because `pythonpath = ["src"]` in the pytest configuration and a `sys.path.insert` at the top of
fourteen of the sixteen Python entry points in `bin/` do the same for the tests and the commands
(`bin/bombadil-signal` and `bin/bombadil-promise-check` use the standard library only and need no path).

Other layers need more than Python:

| Layer | Needs |
|---|---|
| Mail add-on tests (JavaScript) | `node` 22 or later on `PATH`, nothing else: no package install, no Thunderbird. `tests/test_mail_addon.py` skips without it |
| Mail tests on a real Thunderbird | an unpacked Thunderbird (`BOMBADIL_TEST_THUNDERBIRD`, else `~/.cache/bombadil-lab/thunderbird-157.0/thunderbird`, which `tests/mail/lab/fetch-thunderbird.sh` downloads) and `dovecot` on `PATH`; one test in `tests/test_mail_engine.py` needs `Xvfb` and `xwininfo` instead of `dovecot`. They skip without them (see [The tests of Mail](#the-tests-of-mail)) |
| dev session | a Hyprland desktop with `quickshell` (panels, drawers and app placement need Hyprland; the bar alone also ran under sway in the desktop test); `pyside6` only to create or open apps, the Mail window included; `zellij` and `foot` only for coding sessions. Mail runs on its fake engine, so no Thunderbird is needed, and connections run on theirs, so no Slack account, no key and neither `httpx` nor `mcp` is needed |
| desktop test | Docker, and a self-contained `claude` binary (`CLAUDE_BIN`); the idle watch after it needs nothing more |
| ISO build | an Arch host with `archiso` and `npm`, or Docker or Podman (`scripts/build-in-container.sh`); `BOMBADIL_TEST_ENTRIES=1` adds the boot entries the VM tests use, and `BOMBADIL_NO_DRIVERS=1` leaves out the driver packages, about 490 MB, for a quick test build |
| ISO smoke | `qemu-system-x86_64`, OVMF firmware (`edk2-ovmf` or `ovmf`), a built ISO, and `qemu-img` for the install modes; the install modes need an ISO built with `BOMBADIL_TEST_ENTRIES=1`, `MODE=refresh` also an older ISO (`OLD_ISO`), and `MODE=update` also Docker or Podman and port 8123 on the host (it builds a newer package and serves it); KVM is optional. 8 GiB of memory for the guest of an install ([what the host needs](vm-testing.md#running-it), and [two runs side by side](vm-testing.md#two-runs-side-by-side)) |
| installed disk | `scripts/wsl-vm.sh` as root on an Arch host or under WSL, with KVM; or the ISO and `scripts/run-vm.sh` by hand |
| VM tools | an installed disk at `out/bombadil.qcow2`, a VM started by `scripts/run-vm.sh` (KVM and a display), Python 3 on the host, and `BOMBADIL_TREE` set to the checkout |
| btrfs kernel VM | Docker or Podman, and `qemu-system-x86_64`; KVM is optional |
| real pacman on a signed repository | Docker or Podman and a network for the container's own packages (`tests/repo/run.sh`); no VM and no KVM |

## Run the tests

```sh
pytest                          # everything; the QML files skip without PySide6
pytest -q -x -k pill            # a few, stop at the first failure
pytest tests/test_agentd.py     # one file
BOMBADIL_SCREENS=/tmp/shots pytest tests/test_stone_qml.py    # also save pictures of each state
QT_QPA_PLATFORM=offscreen pytest tests/test_tips.py tests/test_tip_truth.py tests/test_agentd_tips.py   # Tips
ruff check src tests bin scripts share iso
python3 docs/tools/check_docs.py --mermaid    # the file checks of the docs: links, anchors, leaks, diagrams
```

The configuration defines no markers. Selection is by file or `-k`. Async tests carry
`@pytest.mark.asyncio` (strict mode: `asyncio_mode` is not set), on the test or, in
`tests/test_mail_bridge.py`, `tests/test_mail_service.py`, `tests/test_mail_e2e_real.py`,
`tests/test_connect_mcp.py`, `tests/test_connect_service.py`, `tests/test_connect_slack.py` and `tests/test_ws.py`,
once for the module in its `pytestmark` (see Conventions). Three
tests need root and skip without it: `test_real_kernel_events_parse` in `tests/test_brain_fanotify.py`,
`test_real_fork_events` in `tests/test_brain_forks.py` and
`tests/test_brain_watch.py::test_the_service_end_to_end` (which also needs `setpriv` and a working
fanotify filesystem mark). The container ran as root, and the last of them passed there on 2026-11-08.

Run `pytest` in the foreground, or with SIGINT reset to its default. A parent that ignores SIGINT (a
background job started with `&` in a script, some job runners and CI) hands that on, and Python keeps
it ignored. Stop's SIGINT then does nothing to the child that
`tests/test_agentd.py::test_a_stopped_turn_sends_no_more_plan` starts, so that test fails every time
(checked on 2026-10-01 with SIGINT ignored). It can also fail with SIGINT at its default: see the next
table.

What collects, and what skips, depends on what is installed. On 2026-11-12, without PySide6, `pytest
--collect-only -q` collected 6482 tests in 103 of the 130 `test_*.py` files at `7d37bc5` and ended with `2 errors
during collection` (5695 in 94 of 114 at `24c836c`, 4728 in 80 of 97 at `f0485c2`, 3636 in 68 of 84 at `ca7f80a`, and 3484 in 65 of 80 at
`7176e55`). The two errors are `tests/test_connect_slack.py`, which imports `httpx`, and
`tests/test_connect_mcp.py`, which imports `httpx2`; no extra declares either. Pytest stops at a collection error
and runs nothing, so `pytest` on `.[dev,apps]` needs `pip install httpx mcp` first (`mcp` brings `httpx2`), or
`--ignore` for those two files, which collected the same 6482 with no error. With both packages installed it
collected 6747 tests in 105 files. Of the four test files added between `7176e55` and `ca7f80a`
(`tests/test_dev.py`, `tests/test_away.py`, `tests/test_agentd_away.py` and `tests/test_sessions_qml.py`), three
collect tests: `tests/test_dev.py` has 26 (25 at `ca7f80a`), `tests/test_away.py` 75 and `tests/test_agentd_away.py`
11. The fourth, `test_sessions_qml`, is one of the 27 files that skip as a whole without PySide6: `test_appkit_agent`,
`test_appkit_kit`, `test_appkit_native`, `test_bar_clock`, `test_brain_app`, `test_connect_cards_qml`, `test_desk_cards_qml`, `test_desk_drag_qml`,
`test_desk_qml`, `test_diagram_qml`, `test_found_qml`, `test_level_qml`, `test_mail_app_backend`, `test_mail_app_qml`, `test_motion`,
`test_notice_qml`, `test_pill_keys_qml`, `test_pill_qml`, `test_rest_qml`, `test_sessions_qml`, `test_stone_qml`,
`test_tip_scene_qml`, `test_tip_truth`, `test_tips_app_backend`, `test_tips_app_qml`, `test_tips_card_qml` and
`test_widgets_card_qml` (`test_found_qml` and `test_rest_qml` import the modules that skip). Thirteen files were added after `ca7f80a`, and [the table of where
each kind of change is tested](#which-layer-covers-a-change) gives their counts: twelve collect tests and
`test_motion` skips as a whole. Seventeen more were added after `f0485c2` (`test_agentd_connect`, `test_browserd`,
`test_cardmake`, `test_connect_cards_qml`, `test_connect_client`, `test_connect_e2e`, `test_connect_mcp`,
`test_connect_service`, `test_connect_slack`, `test_connect_store`, `test_connect_tools`, `test_connect_watch`,
`test_notifications`, `test_plaintext`, `test_proposals`, `test_slack_setup` and `test_ws`, whose coverage
[Connect](../architecture/connect.md) lists): fourteen collect tests with no extra package,
`test_connect_cards_qml` skips as a whole without PySide6, and the two that import `httpx` and `httpx2` do not
collect without them. Sixteen more were added after `24c836c`: `test_agentd_desk_keep`, `test_appkit_internal`,
`test_desk_keep`, `test_installer`, `test_installplan`, `test_launcher_keep`, `test_remote`, `test_tip_scene` and
`test_vitals_calm` collect tests with no extra package, and `test_pill_keys_qml`, `test_tip_scene_qml`, `test_tip_truth`,
`test_tips_app_backend`, `test_tips_app_qml`, `test_tips_card_qml` and `test_widgets_card_qml` skip as a whole. Four
came with the package on 2026-11-13 (`test_packaging`, `test_homefix`, `test_version` and `test_vm_harness`) and seven
with the laptops on 2026-12-25, of which `test_level_qml` and `test_bar_clock` need PySide6: 141 `test_*.py` files
with those. The way back after a failed start added four more that day (`test_recovery_card_qml` needs PySide6), and the tree
then had 174. Five more
files skip tests one at a time: 19 tests in `test_appkit_reload.py` and 15
in `test_appkit_runtime.py` call `pytest.importorskip("PySide6")` inside the test, and 36 of the 39 tests of
`test_welcome_qml.py` and 26 of the 29 of `test_persona_card_qml.py` skip when the file's own import of PySide6
failed, so the three tests of each that read the QML as text still run; 95 of the 288 tests of `test_tips.py` on 2026-11-12 (the
ones that draw a tip's card, poster and stage offscreen) skip for want of PySide6's QtQuick and one for want of the
Inter font, so the rest of the file, which holds the table's rules, what a machine can back, the state and the
evidence, still runs. `test_installer.py` skips 3 tests for want of `shellcheck`, and `test_boot_console.py` and
`test_vm_harness.py` skip theirs, while `test_lock.py` and `test_driver_sets.py` leave that part of a test out. Of the ten files of the browser hands,
`test_wheel_qml` skips as a whole without PySide6. Without a real Chromium `test_hands_chromium` and `test_hands_guard`
skip as a whole, and so do 76 of the 79 tests of `test_hands_takeover`, 30 of the 67 of `test_hands_page`, two of the 63 of
`test_agentd_browser`, two of the three of `test_smoke_hands` and one of `test_leaving` (counted on 2026-12-25). The Chromium is one that Playwright downloaded or one on the
`PATH`; `PLAYWRIGHT_BROWSERS_PATH` says where Playwright's are. `tests/test_wallpaper.py` skips five tests that need
`PySide6.QtGui` and two that draw the picture again and need `pillow`, `numpy` and `cairosvg`, which no
extra installs, so those two stay skipped with `.[dev,apps]`. The mail tests that need a real
Thunderbird skip on their own (see [The tests of Mail](#the-tests-of-mail)). Seven more
were added after `7d37bc5` with the day: `test_agenda`, `test_calendar_setup`, `test_calls`, `test_ics` and
`test_today` collect tests with no extra package, `test_connect_calendar` needs `httpx`, and `test_today_qml`
skips as a whole without PySide6, so 28 files do. On 2026-12-25 four files end in a collection error without
`httpx` and `mcp`: those two and `test_connect_calendar` and `test_connect_e2e`. Two more, `test_standing` and
`test_autopilot`, came with promises and Autopilot, and `test_routines`, `test_routine_turns` and
`test_promise_check` with routines, and all five collect with no extra package. The loop brought twenty-four
`test_loop_*` files, `test_mcp_asks`, `test_noticed_app` and `test_noticed_with_service`: `test_loop_qml`,
`test_loop_fixes_bar_qml` and the two on the Noticed window skip as a whole without PySide6, so 32 files do now, and the
others collect with no extra package. `test_channels`, `test_publish`, `test_release` and `test_updates` came with
signed updates and need none either, the four `test_recovery*` files with the start that puts itself
back, and `test_memory`, `test_memory_words` and `test_agentd_memory` with the memory: 191 files in all. In that count 108 of the 311
tests of `test_tips.py` skip without PySide6. Counts move with every
change; `pytest --collect-only -q | tail -1` gives the count for your checkout. The whole suite was not run on
2026-11-08, 2026-11-09 or 2026-11-12, so no pass count or time is given for it. The slowest single tests are the waits in
`tests/test_launcher.py` (two of 10 s and two of 5 s, 33 s for the file on 2026-11-08) and
`tests/test_brain_watch.py::test_the_service_end_to_end` (3 s). `tests/test_mail_service.py` and
`tests/test_mail_engine.py` together took 69 s on that date. On 2026-11-09 `tests/test_slack_setup.py` took
157 s, `tests/test_connect_mcp.py` 48 s and `tests/test_browserd.py` 28 s; no other file added after `f0485c2`
took more than 12 s. On 2026-11-12 `tests/test_launcher.py` took 32 s, `tests/test_agentd_tips.py` 27 s and
`tests/test_signin.py` 21 s, and no other file run that day took more than 6 s.

On 2026-10-01 (Python 3.11.15, pytest 9.1.1, pytest-asyncio 1.4.1, PySide6 6.11.2) a whole run with
`.[dev,apps]` and `cryptography` had no failure, and these were the failures that other setups gave:

| Failure | Count | Cause | Environment-only? |
|---|---|---|---|
| `test_vault_*` and `test_lists_from_native_types_are_real_arrays` in `tests/test_appkit_native.py` | 27 | `cryptography` is not installed, so `Vault.create` returns false | Yes. With the package installed that file passed (70 of 70), and no extra declares it. Neither that file nor `vault.py` has changed since |
| `test_a_stopped_turn_sends_no_more_plan` in `tests/test_agentd.py` | 1, in a `.[dev]` run | the assertion that the child wrote its last step on its way out (`u3`, line 1624 on 2026-11-12 and line 1652 now) failed. SIGINT was at its default. The test passed in the run with `cryptography` and in 18 runs of it alone (six on an idle machine, twelve with eight busy loops running) | Not established |

With `cryptography` installed and SIGINT at its default, nothing failed in the run with `.[dev,apps]`. The
table is not a complete list of what can fail: `tests/test_appkit_native.py::test_agent_talks_to_agentd`
can (see Known gaps).

A run also reports pytest warnings, each a stray thread exception in a test stand-in. One
appears in every run: a `BrokenPipeError` in the `serve` function of the `_agentd` stand-in
(`tests/test_mcp_server.py`, line 149, the greeting's `conn.sendall`). It writes its greeting after the
client has hung up, and pytest reports it against
`test_without_a_turn_the_job_tool_says_so_and_asks_nobody` (seen again on 2026-11-08: 32 passed, 1
warning, on 2026-11-09: 46 passed, 1 warning, and on 2026-11-12: 48 passed, 1 warning). The other appears sometimes: a `PytestUnhandledThreadExceptionWarning` from the `_browse` thread
of the `FakePanel` stand-in (`tests/test_signin.py`, line 63, an `http.client.IncompleteRead` that the
`except OSError` does not catch), reported against
`tests/test_agentd_signin.py::test_hidden_panel_and_show`; it did not appear in the runs of 2026-10-01. No
test fails because the container has no Hyprland, no systemd or no snapper: the tests fake each of them
(see Conventions).

`ruff check` has one setting, `line-length = 110`, and otherwise uses ruff's default rules; nothing pins
the version. With ruff 0.15.20 it reported 72 findings on `src tests bin scripts share iso` on 2026-11-12 at
`7d37bc5` (67 at `24c836c`, 63 at `ca7f80a` and `f0485c2` on 2026-11-09, and 62 on 2026-11-08), none under `src/`,
`share/` or `iso/`: 22 in `scripts/vm-tools/` (`agentprobe.py` and `scratch_api.py`: 13 `E701` and 9 `E702`, several
statements on one line), 32 in `tests/mail/lab/` (the lab's question scripts) and 18 in the rest of `tests/`: six
lambda assignments (`E731`), six imports below code (`E402`: two in `tests/desktop/driver.py`, which imports
`bombadil` after it puts `src/` on the path, and two each in `tests/test_connect_cards_qml.py` and
`tests/test_mail_addon_real.py`), two unused imports (`F401`), three redefinitions of the name `devtools` in
`tests/test_signin.py` (`F811`) and one ambiguous variable name in `tests/test_tips_app_qml.py` (`E741`). The five
added since `24c836c` are the three in `tests/test_signin.py`, the lambda assignment in
`tests/test_widgets_card_qml.py` and the variable name in `tests/test_tips_app_qml.py`. Ruff 0.16.9, the version that
`pip install '.[dev]'` fetched on 2026-10-01, applies more default rules and reported 634 on the same command at
`7d37bc5` (552 at `24c836c`, 543 at `f0485c2` and 541 at `ca7f80a`), and 674 on 2026-12-25 with the day and the loop
in the tree. The command
does not cover Python scripts without a `.py` extension, because ruff scans a folder for `*.py` only: the
thirteen Python entry points in `bin/` and the eight VM tools `serialpump`, `vmsh`, `vmpy`, `vmin`, `vmlink`,
`vmlogin`, `stonecrop` and `lifttrace`. Named on the command line, the twelve that `bin/` held on 2026-11-12
(`bombadil-signal` among them; `bombadil-probe` came later) were clean and the eight VM tools reported 47 (0.15.20). `ruff check .` also reaches
`docs/tools/check_docs.py` and reported 73. `ruff format --check` would reformat 278 of the 291 Python files in
those folders (253 of 266 at `24c836c`), and 279 of 292 with `docs/tools/check_docs.py`
(`ruff format --check .`; 0.15.20), so the formatter is not applied.

## How it works

Six layers. Each of the second to the fifth adds a real part that the one before fakes or leaves out
(the Python code, then Qt Quick, then a compositor and the real CLI, then the booted image). The sixth
drives the image of the fifth while you keep it running. The solid arrows run from the cheapest layer to
the booted image. The dashed arrow shows that `vmsmoke` replays the smoke test in a VM you keep running.

```mermaid
flowchart LR
    F["File checks<br/>no Bombadil process starts"] --> A["pytest unit tests<br/>Python only"]
    A --> B["QML tests<br/>PySide6, Qt offscreen"]
    B --> C["Desktop test<br/>Docker, headless sway, scripted API"]
    C --> D["ISO smoke<br/>booted image in QEMU"]
    D -.->|"vmsmoke replays it"| E["VM tools<br/>drive a running VM"]
```

| Layer | Real | Faked | Proves | Run it |
|---|---|---|---|---|
| file checks | the files of the checkout, read as text | everything they describe: no Bombadil process starts; a few tests run short bash or Python scripts on copies of the files, and `--mermaid` starts a renderer | every relative link and anchor in the docs resolves, no name or token has leaked, every Mermaid diagram renders (`docs/tools/check_docs.py`, see [documenting.md](documenting.md#checking-your-docs)); the ISO profile, the units, the tokens, the brand files and the boot parameters hold what the code relies on (`tests/test_iso_profile.py`, `test_theme.py`, `test_brand.py`, `test_boot_console.py`); the driver sets are whole and fit the image's kernel, and `greetd` waits for the graphics driver no longer than it may (`tests/test_driver_sets.py`, `test_boot_console.py`, both on stand-ins); the smoke's picture checks ask a capture that gave up again with more time (its `picture()` function, run in bash in `tests/test_iso_profile.py`); the shortcuts that Hyprland fires for the pill's keys are the ones the bar registers, on the edge it listens to (the same file); the installer's own decisions run as sourced functions on temporary folders: what it refuses, what GRUB and the new disk's files are given, what `install/carry.list` brings (the desk's places and what Tips has taught among it) and a live home with nothing to carry, and what a refresh keeps and never replaces (`tests/test_installer.py`, with the plan it reads in `tests/test_installplan.py`) | `python3 docs/tools/check_docs.py --mermaid`; `pytest tests/test_theme.py tests/test_iso_profile.py tests/test_brand.py tests/test_boot_console.py tests/test_installer.py tests/test_installplan.py` |
| pytest unit tests | the Python code, sockets in a temp folder, plain files, SQLite files (the brain, the mail service); as root, a real fanotify mark and process-event socket in three brain files (`test_brain_fanotify.py`, `test_brain_forks.py`, `test_brain_watch.py`); the connection service and the browser service on real sockets in a temp folder (`test_connect_service.py`, `test_browserd.py`), and a real headless Chrome for the tests of the browser service, of the Slack setup and of the browser hands that need one (they skip without it) | Hyprland, snapper, systemd, btrfs (a recorded mount table), zellij and foot (`FakeZellij` in `tests/test_dev.py` records the commands and keeps the sessions it was asked to start), `/proc` and the cgroup tree (recorded text), the computer's own parts (made-up `/sys` trees in `tests/fake_sys.py`), the programs behind a laptop's keys, its lock and its sleep (`wpctl`, `brightnessctl`, `hyprctl`, `systemctl`, `passwd`, `systemd-inhibit`), the provider CLIs (`providers.Fake`, a `Scripted` adapter, a scripted CLI that refuses with a 429), Thunderbird (the service's `FakeEngine`, a stand-in program), `bombadil-app check`, the voice's bars and clock (`Client` and `Clock` in `tests/test_voice.py`), Slack and the work tools (`FakeSlack` and `FakeMcp` in `tests/connect_fakes/`), the connection service in agentd's tests (`StubConnect`), the browser service in agentd's tests of the hands (`StubBrowserd`), Chromium's debugging port (`FakeChrome` in `tests/browserd_fakes/`), the person at the page (a second DevTools connection whose input is trusted and carries no mark, `Person` in `tests/browserd_fakes/hands_stage.py`) | the socket protocol and turn lifecycle, provider stream parsing from recorded output, the resting state and the finder, the machine's readings, notices, tool results, plain-word narration, the launcher, jobs, the desk model (with a card folded by hand), card checking, picture parsers, the brain's store, watcher stream, writer attribution and search, the mail service and its press, `bombadil watch` and `history` (a command that Stop ended reads stopped, not failed), coding sessions (`dev.py`: the registry, the states a tool's hooks move a session through, the launcher's words for them, the hook program `bin/bombadil-signal` run as a program, and the three managed hook files parsed as JSON and TOML, with `share/zellij/config.kdl` only checked to exist), the Away card's rows (`away.py`), a restarted daemon keeping the conversation and the session's model, the voice (the persona file, the greeting engine and the lines it picks, the readers of what happened while the person was away, and agentd's name card, welcome line and goodbye), Tips (the table, what a machine can back, what counts as tried, agentd's card, and the vocabulary and the checker of a tip's scene), keeping a widget on the desk (kept, needed or put away, the words and presses that set it, a Machine that is calm when kept), remote control (`bombadil remote` against a scripted tmux and claude), the plan the installer reads, the day, promises, watchers and routines, the self-improvement loop (what is counted and offered, the probes against recorded states, and what a report may carry), what the computer is made of and which drivers it needs (`hardware.py`), the scripts of the laptop's keys, the lock and sleep run for real, Hyprland's configuration run in a real Lua, what keeps the machine awake while something works (`awake.py`), and messages and connections (the service's protocol and its checks of who may talk, the Slack and work-tool drivers against a played Slack and work tracker, proposals and the press, the three kinds of card as agentd builds and checks them, agentd's side of them, the browser service and the Slack setup, and how a notification becomes a notice; [Connect](../architecture/connect.md) lists the files), and the browser hands (an act waits for the page, the person's hand ends it, which buttons are the person's, what the agent is told, and what the next turn hears; [Browser hands](../architecture/browser-hands.md#tests) lists the files) | `pytest` |
| QML tests | the QML files, Qt Quick, the kit's native types, pixels | agentd in the shell tests, which send the events it would (the `Agent` type's tests run a real `AgentD` on a Unix socket: with the fake provider in `test_appkit_native.py`, with a scripted CLI in `test_appkit_agent.py`); the brain in the Focus window's tests (`test_brain_app.py`); the mail service on its fake engine, in a thread, in the Mail window's tests; agentd's side of a draft in the connection cards' tests (a small stand-in in `tests/test_connect_cards_qml.py`); Quickshell's notification module (`tests/qml/quickshell_stub/`); the compositor | a component loads with no warnings, binds to the events, draws the right face, reacts to clicks and keys, a card or a strip dragged by its title is grabbed across the desk's three windows (`tests/test_desk_drag_qml.py`), and a picture asked for beside a window takes about 560 px, wider than the 360 px pill, or what the rails leave of a smaller screen and never under 360 (`tests/test_desk_qml.py`), the dots, chips and peek of coding sessions follow agentd's `dev` message (`tests/test_sessions_qml.py`), the Away card is drawn from its `away` message (`tests/test_desk_qml.py`), the name and voice card and the welcome line follow agentd's messages (`tests/test_persona_card_qml.py`, `tests/test_welcome_qml.py`), and every movement has a still version under reduced motion (`tests/test_motion.py`), the faces of the message, task and list cards that connections make follow agentd's messages, a typed reply goes to agentd as it was typed and the button is lit only for what the card drew, and the bar's own notification server hands every notification to agentd (`tests/test_connect_cards_qml.py`; the Reply chip's hold on the keyboard is in `tests/test_notice_qml.py`), the Widgets card is drawn from the desk's state (`tests/test_widgets_card_qml.py`), the row "You have the browser" follows agentd's `wheel` message through turns, notices and a lost socket (`tests/test_wheel_qml.py`), the pill's global shortcuts give it the keyboard and taps that arrive together count once (`tests/test_pill_keys_qml.py`), the level that a volume or brightness key changed is drawn over the line for a moment (`tests/test_level_qml.py`), a wait that matters in the bar goes by the time when frames are slow, and a still window is not drawn again because another one moves (`tests/test_bar_clock.py`), the stone's knock is a cue that ends and comes back as one beat (`tests/test_stone_qml.py`), and Tips is drawn: the card for every tip inside the real rail (`tests/test_tips_card_qml.py`), a tip's scene frame by frame from its clock (`tests/test_tip_scene_qml.py`), the window that plays one tip and runs nothing of what it shows, with its backend against a fake agentd (`tests/test_tips_app_qml.py`, `tests/test_tips_app_backend.py`), and every sentence a scene shows held to the code that says it (`tests/test_tip_truth.py`), the day's card is drawn (`tests/test_today_qml.py`), and the "noticed" chip, its card and the Noticed window are drawn and press what the person pressed (`tests/test_loop_qml.py`, `tests/test_noticed_app.py`) | `pytest` with `.[apps]` |
| desktop test | Quickshell, agentd, the real Claude Code CLI (also inside zellij and a `foot` window, as a coding session, with the ISO's managed hook file installed), `bombadil` commands, a Wayland compositor (sway), a virtual pointer (`pointer.py`), the mail service (`bin/bombadil-mail`), a session bus (`dbus-daemon`) with the bar's own notification server on it, the connection service (`bin/bombadil-connect`), the clipboard (`wl-paste`), and, after the driver, `tests/desktop/idle.py`, which leaves the bar, agentd and the brain alone | the model (a scripted Anthropic API, which can also refuse as a used-up plan does), the mail engine (`BOMBADIL_MAIL_ENGINE=fake`), the connection engine (`BOMBADIL_CONNECT_ENGINE=fake`: an invented workspace and tracker), the machine's readings (injected), Hyprland, systemd, snapper | the pieces work together: timings, a key press to the screen, Stop ends everything a turn started, pictures streamed into the bar (one beside a window drawn wider than the pill), the desk and its cards (also dragged with a real pointer), the Away card, the model words, the AI at rest and the finder, a mail notice from the service to the line, the wallpaper, the name and voice card asked at the first sign-in, saved with Enter and brought back by the word `voice`, with the name in the next turn's system prompt, a real Claude Code started by name from the pill in zellij with a viewer window, its dot moving with its hooks, a notification posted on the session bus becoming a notice with Reply and Open, a message in the service reaching the bar as a notice and then a card, a reply typed with real keys and sent by one real click, and the agent's draft lit for the person's press and sent by nothing else, a widget kept on the desk or put away by the Widgets card and by words, the Tips card and the Tips app, a repeat that the loop counted, offered in the "noticed" chip and made into a word by a press, and, in `idle.py`, what the desktop costs left alone: the bar, agentd and the brain together under a tenth of a core and no window of the bar drawing more than a quarter of a frame a second on average, in each of four quiet scenes | `tests/desktop/run.sh` (a couple of minutes more for the idle watch) |
| ISO smoke | the built image, Hyprland, greetd, systemd and the two user services it kills (`bombadil-agentd`, `bombadil-shell`), zellij and `foot` for a coding session, the installer (a whole disk, a planned install with a password, and a refresh), GRUB's way back from a desktop broken on purpose, the `bombadil` package (what it owns and turned on, and an update of it that is undone), GRUB's password prompt typed on a USB keyboard, the lock (`hyprlock`) with a password typed by the host, a volume key, NVIDIA's driver installed from the stick on a machine that has no such chip, snapper on btrfs, the brain's watcher on the installed btrfs layout, the mail user unit and Hyprland's window rule for Thunderbird's windows, the connection service's system unit, the browser service's user unit, the machine's hands on a local page in the real browser panel under Hyprland's own mouse, and the session bus with the bar's notification server on it | the model (the coding-sessions block starts a shell session, so no tool and no model is involved); sign-in uses a stand-in login, plus the real Codex and Claude pages when the VM has internet; the mail service runs on the fake engine (the image has no mail account), and `foot` windows with Thunderbird's class stand in for its windows; the connection service is put on its fake engine through a drop-in for the checks that need a connection (the image has none), and `notify-send` stands in for a web page's notification | a booted machine does what the product promises: session, bar, panels, apps, a shell coding session in its own scope and slice with a floating viewer window that needs no provider login, pictures (after a wait for a calm guest, and asked again with more time when a capture runs out of it), the pill keys, the user services coming back after a kill, mail, connections (the service's account, unit and closed state directory, its answers on the fake engine, and a notification on the session bus becoming a notice), sign-in, the name and voice card with the `voice` word, what the session costs left alone (`idle-cpu`), what agentd and the bar say of themselves to the loop, with its prober, its commands and the `asks` tool (`loop-*`), a lock that a wrong password and a crash do not open, install, the layout of the installed disk (`layout-*`), the brain, restore points filed so snapper may prune them (the installed config keeps 30; no cleanup is run), undo over a reboot, a start that fails twice and is taken back by the third, an encrypted install that asks for its password once, and a refresh that keeps the home folder and then puts the old system back | `scripts/test-vm.sh` in seven modes: `live`, `MODE=install`, `MODE=install-encrypted`, `MODE=refresh OLD_ISO=old.iso`, `MODE=update`, `MODE=recover` (installs, updates the package from a newer build that the host serves, and undoes the update) and `MODE=installed` (boots the disk the last install run left, the undo's second boot, at its password prompt too; it exits 2 when there is no `out/test/disk.qcow2`). See [vm-testing.md](vm-testing.md) |
| VM tools | a running VM you keep | the model, when agentd is pointed at `scratch_api.py` | a shell, keys, clicks and screenshots on a VM without a window; `vmsmoke` runs the smoke inside it; `stonecrop` and `lifttrace` measure what the screen shows | `scripts/vm-tools/` |

Beside the layers, `tests/vm/btrfs-kernel.sh` boots Arch's own kernel on the installed disk layout for
a test folder you provide. It is a harness for facts a container cannot give, not a stage between the
layers (see [the btrfs kernel VM](#the-btrfs-kernel-vm)).
`tests/repo/run.sh` is the other one: it runs `tests/repo/e2e.sh` in a throwaway Arch container, with real pacman
and real signatures, for what a pytest test cannot show and a VM boot is too slow to show (an update that must be
refused, a computer with no server, a new key that arrives in a release); the Packages workflow runs it on every change.
`tests/repo/smoke-signing.sh` runs the smoke's signing functions against the same real pacman. The pytest tests of the
release scripts (`tests/test_release.py`, `tests/test_channels.py`, `tests/test_publish.py`) run with the rest of `pytest`
and need no container, no pacman and no network ([Releases](../architecture/releases.md#tests) says what each proves).

### Which layer covers a change

Solid arrows are where the test goes. Dashed arrows are a second layer to run when the change
crosses a process or the compositor.

```mermaid
flowchart LR
    c1["agentd, provider, launcher, jobs, rest, finder, away, voice, tips, desk keeping, remote control, coding sessions, mail service, connection service, the day, promises, watchers, routines and Autopilot, the loop, this computer"] --> U["pytest unit tests"]
    c2["os-mcp tool"] --> U
    c3["card or picture"] --> U
    c3 --> Q["QML tests"]
    c4["kit component or native type"] --> Q
    c5["pill, line, desk, Widgets card, session dots, stone, name card, message, task and day cards, Tips card and app, noticed chip, card and window"] --> Q
    c6["theme token"] --> U
    c6 --> Q
    c7["ISO profile, installer, boot, drivers, keys, lock, sleep"] --> U
    c7 --> S["ISO smoke"]
    c1 -.-> D["Desktop test"]
    c5 -.-> D
    c2 -.-> S
```

Where to add a test for each kind of change:

| Change | Add the test to | Pattern to copy |
|---|---|---|
| agentd: a message, a turn step, the queue, setup | `tests/test_agentd.py`; the sign-in flow in `tests/test_agentd_signin.py`; the AI at rest in `tests/test_agentd_rest.py`; what the finder offers in `tests/test_agentd_found.py`; the Away card's messages and ops in `tests/test_agentd_away.py` (11 tests); agentd's side of keeping a widget (the shell's presses, the words and the agent's `desk` tool) in `tests/test_agentd_desk_keep.py` (15 tests); agentd's side of connections (the notices, the cards, the press and the agent's tools) and of the day (the word, the card, a private link that was typed) in `tests/test_agentd_connect.py` (100 tests); agentd's side of the browser hands (whose the browser is through turns, `continue`, `send it`, Stop, which links are held back, what the next turn is told and what the log keeps) in `tests/test_agentd_browser.py` (79 tests) | `agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())` with `_start`, `_ask`, `_read_until` (the sign-in file has its own `_start`, `_send` and `_until`; the rest and found files import `Scripted`, `_start` and `_ask` from `test_agentd` and add the `Cli` class, a scripted CLI that refuses with a 429 until its mode is flipped; the connection file imports its helpers from `test_agentd` and adds `StubConnect` and the `connect_paths` fixture from `tests/connect_agentd_stub.py`; the desk-keeping file imports `Scripted`, `FakeVitals` and its turn helpers from `test_agentd`) |
| a provider adapter, or what a CLI prints | `tests/test_providers.py`, with a recorded line file in `tests/fixtures/`; the one-shot command the brain uses (`describe_command`) in `tests/test_brain_describe.py`; whether a failed turn is the account's limit (`limit`, `waiting`) in `tests/test_limit.py` (Claude's `limit` takes the CLI's own `api_error` code: `usage_limit_reached` is a used-up plan, `model_requires_usage_credits` and `long_context_credits_required` are not); which model a turn asks for (Claude defaults to Sonnet, `use opus` and `use sonnet` switch the session without writing `config.toml`) in `tests/test_config.py` (`model_for`), `tests/test_launcher.py` (the words), `tests/test_agentd.py` and `tests/test_agentd_signin.py` (the switch) | `_kinds(p, "claude-plan.jsonl")` |
| the plain words of a step or a risk | `tests/test_narrate.py`, which has several parametrized tables: a shell command is a row of the `(command, text, risk)` table, an os-mcp tool a row of the `(name, args, text, done)` table of `test_tools_in_plain_words`, named `mcp__bombadil-os__<tool>` | a row of the table that matches |
| a launcher word | `tests/test_launcher.py`; the words for coding sessions (`claude acme`, `end reviewer`, `sessions`) in `tests/test_dev.py`; the words that keep or put away a widget (`keep machine`, `widgets`) in `tests/test_launcher_keep.py` (70 tests); the words for remote control in `tests/test_remote.py` (39); what `today` and `connect calendar` do once they are matched in `tests/test_agenda.py`; what Autopilot's words do in `tests/test_autopilot.py`, and `run <name>` and `hold everything` in `tests/test_routines.py` | `launcher.match(text, app_list=[])`; `_lx()` in `test_launcher_keep.py`; `launcher.match(text, [], d)` with the `Dev` of `_dev()` for the session words |
| an os-mcp tool | `tests/test_mcp_server.py` (the eight connection tools' listing and wire lines too); the `asks` tool, which reads the loop's counts, in `tests/test_mcp_asks.py`; picture tools `tests/test_cardtools.py`; app tools `tests/test_appkit_tools.py`; what agentd does for each connection tool in `tests/test_connect_tools.py`, and for each browser tool in `tests/test_browser_tools.py` | `make()` and `call(server, "tool", **args)` in the first and last; the `tools` fixture and `call(tools, name, args)` in `test_cardtools.py`; the `fake_check` fixture in `test_appkit_tools.py` |
| a card or a `system_map` subject | `tests/test_cards.py` (checking, layout, text twin, and the message, task and list cards that connections make), `tests/test_cardmake.py` (the builders of those three), `tests/test_today.py` (the builder of the day's list card), `tests/test_sysmap.py` (parsers fed recorded command output, the before and after receipts, and the time each capture is given with `BOMBADIL_BUDGET_SCALE` set or not), `tests/test_diagram_qml.py` (drawn); the faces of the three connection cards in `tests/test_connect_cards_qml.py`, and of the day in `tests/test_today_qml.py` | `fake({...})` from `tests/test_sysmap.py` (`import test_sysmap as fixtures` in the QML tests) |
| a job or a desk widget | `tests/test_jobs.py`, `tests/test_desk.py` (the desk model: rails, places, put-away widgets and a widget folded by hand, which `desk.toml` keeps and a move or `show` gives back); a widget kept on the desk at rest, needed or off, and the reset, in `tests/test_desk_keep.py` (96 tests); the Widgets card in `tests/test_widgets_card_qml.py` (35 test functions, PySide6); their cards and the desk's rules, including where a drop lands, how wide a picture is beside a window, where the rails stop above a row of session chips and the Away card, in `tests/test_desk_qml.py` and `tests/test_desk_cards_qml.py` (`ASKABLE`, the widgets "show" is also a question to, is tested in `tests/test_desk.py`); dragging a card by its title or a chip (the handles, the grab across the three windows, what is drawn) in `tests/test_desk_drag_qml.py` | the `Systemd` stand-in in `test_jobs.py`; the `Desk` helper and `desk_msg` of `test_desk_qml.py`, which `test_desk_drag_qml.py` imports; `fresh()` in `test_desk_keep.py` |
| the machine's readings and the Machine card (`vitals.py`) | `tests/test_vitals.py`: the parsers on recorded `/proc` and cgroup text served by a stand-in file tree, and `Vitals` against a scripted sampler and a clock for the lines it crosses; `tests/test_vitals_calm.py` (71 tests: a Machine the person keeps on the desk, up at rest in a calm shape and cheap to keep, and the card it always was once something is wrong or someone asks); the card in `tests/test_desk_qml.py` and `tests/test_desk_cards_qml.py`; the injected message in the desktop test | `rig()` and `run(v, fake, clock, n, **now)` in `test_vitals.py`, which `test_vitals_calm.py` imports with `reading`. agentd samples the real machine unless `BOMBADIL_VITALS=0`: the autouse `no_vitals` fixture in `tests/conftest.py` sets it, and a test that wants the card passes `vitals=` to `AgentD` |
| what this computer is made of, and which drivers it needs (`hardware.py`, the picture "this computer") | `tests/test_hardware.py` (50 test functions on 2026-12-25: the rows, their sentences and the driver decision for whole laptops and for single parts); the picture and the agent's words for it in `tests/test_sysmap.py`; the launcher's words in `tests/test_launcher.py`. [Hardware](../architecture/hardware.md#extending-it) has the steps for another part or another driver set | the computers of `tests/fake_sys.py`, such as `fake_sys.intel(tmp_path)`: a tree in the shape of `/sys`, with the names that udev's hardware database would answer. `.live()` makes it a stick's. `fake_sys.Sys(tmp_path)` with `.pci(...)`, `.usb(...)` and `.input(...)` builds one part at a time |
| the driver sets on the image (`scripts/driver-sets.sh`, `verify_drivers` in `scripts/build-iso.sh`) and the stick's own step for Broadcom's Wi-Fi (`iso/airootfs/usr/lib/bombadil-live/drivers`) | `tests/test_driver_sets.py` (21); the installer adding a set and taking it out again in `tests/test_installer.py`; the unit on the stick in `tests/test_iso_profile.py` | `Build`, `Image` and `Stick` in `test_driver_sets.py`, with stand-ins for `pacman`, `dkms` and `tar`: nothing is downloaded, built or loaded |
| a key of the keyboard, the lid, the screens or the graphics settings (`bombadil-key`, `share/hypr/bombadil.lua`) | `tests/test_key.py` (48): the script run for real, and the configuration run in a real Lua (`lupa`) against a made-up `hl`; what the bar draws in `tests/test_level_qml.py` (18, PySide6) | the `hyprland` fixture and `card(tmp_path, n, driver, ...)` in `test_key.py`; `LevelBar` in `test_level_qml.py`, over the `Bar` of `test_pill_qml.py` |
| the lock, the idle watch and sleep (`bombadil-lock`, `bombadil-sleep`, `share/lock/`, their units, and the files for logind, polkit and PAM) | `tests/test_lock.py` (54), which also holds every colour of `share/lock/hyprlock.conf` to one of `Theme.qml`; the real lock in the smoke's `lock-*` checks | the `machine` fixture of `test_lock.py` (`Machine`): made-up `systemctl`, `hyprctl`, `passwd` and others that write down what they were asked |
| what keeps the computer awake while something works (`awake.py`) | `tests/test_awake.py` (19), with agentd's calls | `Logind` in `test_awake.py`: a made-up `systemd-inhibit` that holds a file for as long as the real one would hold sleep off |
| how the bar is started (`bin/bombadil-shell`) | `tests/test_theme.py` for the import path, and `tests/test_bar_clock.py` (4, PySide6) for the timers: a real scene with a drawing thread, started through the launcher, whose timer has to run its whole time after a slow frame | `hold_through_the_launcher(tmp_path)` in `test_bar_clock.py` |
| the AI at rest (`rest.py`, `Provider.limit`, `Provider.waiting`) | `tests/test_rest.py` (the state file `rest.json`, a provider's reset time, the words; the tests of a limit's lapse pass the time in, `rest.limit(provider, at)` and `rest.due(provider, at)`, so they do not read the real clock), `tests/test_limit.py` (51 tests: Claude's and Codex's refusals as recorded lines, including the CLI's `api_error` code that tells a used-up plan from a model that needs credits), `tests/test_agentd_rest.py`, `tests/test_launcher_rest.py` (the words that pause and resume by hand), `tests/test_bombadil_ask.py` (`bombadil ask` ends with exit 75 instead of waiting), the pill's line, chips and the AI card in `tests/test_rest_qml.py`, the stone's grey face in `tests/test_stone_qml.py` | `Cli(home, mode="refuse")` in `test_agentd_rest.py`; the `LIMIT` and `PAUSED` messages in `test_rest_qml.py` |
| the finder (`finder.py`) | `tests/test_finder.py` (pure), the `found` message and the press in `tests/test_agentd_found.py`, the chips in `tests/test_found_qml.py` | `_find(text)` with `APPS` and `ASKS` in `test_finder.py` |
| notices, notifications, proposals and the press log (`notices.py`, `notifications.py`, `proposals.py`, `outbox.py`) | `tests/test_notices.py`, `tests/test_notifications.py`, `tests/test_proposals.py`, `tests/test_outbox.py`, and the chips above the pill in `tests/test_notice_qml.py` | `make()` in `test_notices.py` |
| fixing Bombadil itself (`fixes.py`, `bin/bombadil-fixes`, `faults.py`, `fix_lines.py`, the hook and the sign-in unit) | `tests/test_fixes.py`: a made-up installed tree (`BOMBADIL_ROOT`), a made-up project to clone and a stand-in `gh`; no sudo, systemd or network | `box`, the made-up installed system, and `install`, `upgrade` and `offered` in `test_fixes.py` |
| messages and connections (`src/bombadil/connect/`, `bin/bombadil-connect`, `src/bombadil/browserd/`, `bin/bombadil-browserd`) | see [Connect](../architecture/connect.md): the service in `tests/test_connect_service.py`, `test_connect_store.py`, `test_connect_client.py` and `test_connect_e2e.py` (the real service behind a real agentd); the drivers in `tests/test_connect_slack.py` and `tests/test_connect_mcp.py` (they need `httpx` and `mcp`), and the calendar's in the next row; agentd's watch in `tests/test_connect_watch.py` and its tools in `tests/test_connect_tools.py`; `bombadil.ws` in `tests/test_ws.py` and the rule for characters that draw as nothing in `tests/test_plaintext.py`; the browser service and the Slack setup in `tests/test_browserd.py` and `tests/test_slack_setup.py` | the fakes named under Fakes in Conventions: `FakeDriver`, `FakeSlack`, `FakeMcp`, `StubConnect`, `FakeChrome` |
| the machine's hands in the browser (`src/bombadil/browserd/tools.py`, `hands.py`, `handtab.py`, `handpage.py`, `look.py`, `leaving.py`, `share/bombadil/leaving.toml`) | see [Browser hands](../architecture/browser-hands.md#tests): the hand with stand-ins for the page in `tests/test_hands.py` (45 tests); the same in a real headless Chromium, with the frames and the drawing, in `tests/test_hands_chromium.py` (111), who has the browser in `tests/test_hands_takeover.py` (79), what is read and what is hit in `tests/test_hands_page.py` (67) and the guard on whole pages in `tests/test_hands_guard.py` (52); which buttons and boxes are the person's in `tests/test_leaving.py` (1767, one for each control on a page: a site or a word you add to the table gets its line there); the tools, the row, rule 5 and the words for the model in `tests/test_browser_tools.py` (177); agentd in `tests/test_agentd_browser.py`; the row in `tests/test_wheel_qml.py`; the smoke's lines in `tests/test_smoke_hands.py` | `StubBrowserd` with its fixtures in `tests/browserd_stub.py` for everything on agentd's side; `Stage` and `Person` in `tests/browserd_fakes/hands_stage.py` for a real page; `at()` and a `Target` in `test_leaving.py` |
| the day, the calendar copy, `Join` and the line before a meeting (`connect/ics.py`, `caldriver.py`, `calstore.py`, `calendar_setup.py`, `today.py`, `agenda.py`, `calls.py`) | `tests/test_ics.py` (217 tests: the reader on calendar files, repeats and time zones among them), `tests/test_connect_calendar.py` (138: the driver, the copy and the service's ops; it needs `httpx`), `tests/test_calendar_setup.py` (240: the walk on imitation pages, and the words that hold a private link), `tests/test_today.py` (96: the card, the welcome's facts, and the times and words of the line before a meeting, from events, a time and a zone), `tests/test_agenda.py` (134: agentd's side, with when that line is said, said again and taken back), `tests/test_calls.py` (142: which link is a call, the window and the pointer) and `tests/test_today_qml.py` (27, PySide6: the card drawn); `tests/test_agentd_connect.py` takes a line before a meeting through a real `agentd`, as the own watcher of Autopilot's that it is. [Today and the calendar](../architecture/calendar.md) says what each covers. A rule about a real service's file starts as a fixture in `tests/fixtures/calendar/` | `at(h, m)`, `event(...)` and `calendar(...)` in `test_today.py`; the calendar server and `READER` of `tests/connect_fakes/fake_calendar.py`; `GoogleSite` and `OutlookSite` in `tests/browserd_fakes/calendar_pages.py` |
| promises, watchers, routines and Autopilot (`standing.py`, `autopilot.py`, `routines.py`, `upkeep.py`, `bin/bombadil-check`, `bin/bombadil-promise-check`) | `tests/test_standing.py` (120 tests: the units' text, the first look, pausing and stopping, and `bin/bombadil-check` run for real in a temporary folder) and `tests/test_autopilot.py` (51: the lines, the list, its buttons, the tools and the words through a real `agentd`), `tests/test_routines.py` (66: a routine's units and words, when one may run, its turn, "hold everything" and the machine's own timers), `tests/test_routine_turns.py` (45: a run that is cut off, stopped, paused or held, Fix, and what Undo takes back) and `tests/test_promise_check.py` (27: the Stop hook, as a process too), the first four with a stand-in for systemd; the card drawn in `tests/test_connect_cards_qml.py`, and the chip of what a turn kept in `tests/test_pill_qml.py`. `tests/standing/on_systemd.py`, which pytest does not collect, runs the whole path on a real `systemd --user` in about a minute ([how to run it](../architecture/autopilot.md#tests)) | `Systemd` and `Clock` of `test_standing.py`, handed to a `Standing` that `AgentD` takes as `standing=`; `make()` and `fired()` in `test_autopilot.py` |
| coding sessions (`dev.py`, `bin/bombadil-signal`, the managed hooks) | `tests/test_dev.py` (42 tests: names and the launcher's words, the registry, a session's states as a tool's hooks move it, the one line in the pill and Tab, the hook program run as a program, and the three managed hook files parsed as JSON and TOML, with `share/zellij/config.kdl` only checked to exist); the dots, chips and peek in `tests/test_sessions_qml.py`; agentd's side in `tests/test_agentd.py`; the real thing in the desktop test's coding-sessions section and the smoke's `dev-*` checks | `_dev()` and the `projects` fixture of `test_dev.py`, which run a `Dev` on a `FakeZellij` in a temp `~/Projects`; `Bar` and `_s(key, state)` in `test_sessions_qml.py` |
| the Away card (`away.py`) | `tests/test_away.py` (76 tests: what is worth a row since the person left, and the message, with the rows, the sessions and the clock handed in), `tests/test_agentd_away.py` (11: agentd builds the card, tells every bar once, remembers what was seen in `away.json` and puts the card away at the person's next ask), the card in `tests/test_desk_qml.py` and the desktop test | `turn(...)`, `job(...)` and `items([...], since=LEFT, now=NOW)` in `test_away.py`; `_seed(...)`, `_card(r)` and `_daemon()` in `test_agentd_away.py`; `away_msg(...)` in `test_desk_qml.py` |
| the voice: the name and voice card, the welcome line, the goodbye (`voice.py`, `greet.py`, `greet_sources.py`, `persona.py`, `share/voice/lines.toml`) | `tests/test_persona.py` (176 tests: the name check, the file's defaults and its atomic save, the sentence added to the system prompt, the card's rows), `tests/test_greet.py` (200: the engine against a table of every moment and voice, the line budget, the ledger), `tests/test_greet_sources.py` (96: the readers of the turn log, of what was made, of updates, of the drafts that wait and of the coding sessions' registry), `tests/test_voice.py` (101: agentd's side with fake bars and a clock the test moves), `tests/test_voice_launcher.py` (29: the word `voice`), `tests/test_voice_narrate.py` (123: the plain step for an edit of `persona.toml`, and the apps a turn made), `tests/test_voice_providers.py` (49: the system prompt in both providers), `tests/test_voice_watch.py` (6: `bombadil history`); the card in `tests/test_persona_card_qml.py` (29) and the welcome line in `tests/test_welcome_qml.py` (39); the real thing in the desktop test and the smoke's `voice-*` checks. [The voice](../architecture/voice.md#tests) says what each file covers | the `clock` fixture, `make(clock)` and `Client` of `test_voice.py`; `build(...)` and `commit(...)` with a `Ledger` in `test_greet.py`; `write(text)` in `test_persona.py` |
| Tips (`tips.py`, `tip_scene.py`, `share/tips/tips.toml`, the Tips card and the Tips app) | `tests/test_tips.py` (321 tests on 2026-12-25: the table's rules, what a machine can back, the state file, the card, what counts as tried, and the rules and drawn posters of every scene; no agentd), `tests/test_tip_scene.py` (84: the scene vocabulary and its validator, without Qt) and `tests/test_agentd_tips.py` (84: agentd's card, the shell's ops and what agentd counts as tried, on a real socket); with PySide6, `tests/test_tip_truth.py` (30 test functions on 2026-12-25: every sentence a scene shows is one the code says, the tip's own words or a plain reply), `tests/test_tip_scene_qml.py` (64: a scene drawn frame by frame from fixture tips), `tests/test_tips_card_qml.py` (40: the card in the real rail for every tip) and, for the Tips window, `tests/test_tips_app_backend.py` (55) and `tests/test_tips_app_qml.py` (25); [Tips](../architecture/tips.md#tests) and [TIPS.md](../TIPS.md#testing) say what each covers. Tips is off in every other test (the autouse fixture `no_tips`, see Isolation under Conventions). The change that adds something a person can ask ships its tip row and its scene, and these tests fail on a line that does not fit the card or a scene that says what the code does not ([how a tip is added](../TIPS.md#how-a-tip-is-added)) | `Facts` values and `tmp_path` in `test_tips.py`; `tests/tip_fixtures.py` (tips written for the renderer's tests), `tests/tip_truth.py` (the sentences the real code says) and `tests/tips_app_lab.py` (a fake agentd for the Tips app); `machine(...)`, `tips_on()`, `Day` and `Turns` in `test_agentd_tips.py`, which hands a `Tips` to `AgentD` as `tips=` |
| an animation or a transition in QML (`Theme.reducedMotion`) | `tests/test_motion.py` (29 tests, PySide6): the switch and what the motion tokens do under it, the shell and the app runtime setting it from `BOMBADIL_REDUCE_MOTION`, the desk's fold, strips, width, wash and ring, the kit's spinner and bar, and a guard that scans the QML for an animation that forgot the rule; see [motion](../MOTION.md) | `MODES`, the parametrization of a test with the switch off and on |
| Mail (`src/bombadil/mail/`, `share/apps/mail/`, `share/mail/extension/`, `bin/bombadil-mail*`) | see [The tests of Mail](#the-tests-of-mail) | the fixtures named there |
| restore points and undo (`snapshots.py`) | `tests/test_snapshots.py` (a turn's restore point is made with `--cleanup-algorithm number`, so snapper may prune it); the per-turn restore point and undo in `tests/test_agentd.py`, the launcher's undo in `tests/test_launcher.py`, the OS tools in `tests/test_mcp_server.py`; the restore points of `/home`, putting your own files back and `redo` in `tests/test_homeundo.py`, `tests/test_homefiles.py` and `tests/test_homefiles_btrfs.py`. The other snapper command lines (`list`, the rollback) and the installed config that keeps 30 run only in the ISO smoke's undo mode (`snapshot-is-prunable`, `snapshots-are-pruned`, `undo`); `tests/test_iso_profile.py` reads the installer's settings as text | subclass `snapshots.Snapshots` and override `available`, `create`, `list` and `rollback`: `Snaps` (`test_launcher.py`), `FakeSnaps` (`test_mcp_server.py`), or `RecordingSnaps` and `SlowSnaps` over `agentd._NoSnapshots` (`test_agentd.py`) |
| a start that fails and the recovery key (`recovery.py`, `recovery_key.py`, `recovery_card.py`, `shell/RecoveryCard.qml`, `etc/grub.d/12_bombadil_recovery`, the initramfs hook, their units) | `tests/test_recovery.py` (the GRUB script's output and its count run in bash, the started system's half on a stand-in machine, the units and the initramfs script), `tests/test_recovery_key.py`, `tests/test_recovery_card.py` (what agentd sends and to whom) and `tests/test_recovery_card_qml.py` (PySide6); the whole round in `MODE=recover` | `menu_text` and `count` for the GRUB script and the `machine` fixture (`Machine`) in `test_recovery.py`; the `disk` fixture (`Disk`) in `test_recovery_key.py`; `Agentd` and `Keys` in `test_recovery_card.py` |
| `config.toml` and its keys (`config.py`) | `tests/test_config.py` (defaults, per-provider `[models]` and `[effort]`, what `save_user` and `save_choice` keep) | `config.save_user("codex", model="o4-mini")` with the `home` fixture |
| the brain (`src/bombadil/brain/`, `bombadil brain`) | `tests/test_brain_*.py` by part: `core` (store, ingest, rules, actors), `index`, `witnesses` (turns, Chromium history, `pacman.log`, `memory.md`), `watch`, `fanotify` and `forks` (the root watcher), `service` and `client`, `focus` and `this`, `describe`; the Focus window's backend in `test_brain_app.py` | `FakeWatcher` and `make_brain(home, ...)` in `test_brain_service.py`; the `brain` fixture in `test_brain_focus.py` |
| the self-improvement loop (`src/bombadil/loop/`, `bombadil loop`, `bombadil-probe`) | `tests/test_loop_*.py` by part, named as the modules are (`ledger`, `habits`, `route`, `forms`, `offers`, `refine`, `store`, `service`, `probes`, `findings`, `report`, `runner`, `signals`, `versions`, `words`), with the rows a real `agentd` writes in `tests/test_loop_ledger_rows.py`, the commands in `tests/test_loop_cli.py` and one test for each defect that a review found in `tests/test_loop_fixes_*.py`; `tests/test_loop_qml.py` for the chip and card, `tests/test_noticed_app.py` for the window, and `tests/test_noticed_with_service.py` for the window and the service together. [The loop](../architecture/loop.md#tests) says what each covers | the grouping is held to a made-up corpus in `tests/fixtures/loop/`; a rule or a threshold that changes shows there. A new probe needs a fixture that turns it red and one that keeps it green ([how to add one](../loop/probes.md)) |
| a kit component | `tests/test_appkit_kit.py`; add the component to a gallery in `tests/qml/`; the kit's internal components (`Stone`, `TipScene`), which the shell and the built-in apps use and an app the agent writes may not, in `tests/test_appkit_internal.py` (21 tests, run through `bombadil-app check`) | `run(home, qml, body)` |
| a native type (`App`, `System`, `Processes`, `Command`, `Vault`, `TextFile`, `Clipboard`, `Agent`, `Highlighter`, `KitFiles`), or the `Store` component | `tests/test_appkit_native.py` (`Store` is the QML component `share/qml/Bombadil/Store.qml` over `KitFiles`, and its tests are here too); `Agent` against agentd's events in `tests/test_appkit_agent.py` | the `kit` fixture and `make(kit, source)` |
| the app runtime: hot reload, placement, status | `tests/test_appkit_runtime.py`, `tests/test_appkit_reload.py`, `tests/test_appkit_placement.py` | `drive(name, body)` (defined in `test_appkit_runtime.py`, also used by `test_appkit_reload.py`) for hot reload and status; `FakeHypr` and `ScriptedHypr` for placement |
| a shell component | the line, chips and card host: `tests/test_pill_qml.py`; the AI card and the resting pill: `tests/test_rest_qml.py`; the found chips: `tests/test_found_qml.py`; the notice chips, and what a Reply chip does to the keyboard: `tests/test_notice_qml.py`; the message, task and list cards that connections make (`MessageFace.qml`, `TaskFace.qml`, `ListFace.qml`, `Draft.qml`, `DraftBar.qml`) and the bar's notification server (`Notifications.qml`, over the stand-in in `tests/qml/quickshell_stub/`): `tests/test_connect_cards_qml.py`; the day's layout of the list card: `tests/test_today_qml.py`; the dots, chips and peek of coding sessions (`DevState.qml`, `SessionChips.qml`, `SessionPeek.qml`): `tests/test_sessions_qml.py`; the desk: `tests/test_desk_qml.py` and `tests/test_desk_cards_qml.py`; dragging on the desk (`DeskDrag.qml`, with `DeskRail.qml` and `DeskStrips.qml`): `tests/test_desk_drag_qml.py`; the Widgets card (`WidgetsCard.qml`): `tests/test_widgets_card_qml.py`; the Tips card (`TipsCard.qml`): `tests/test_tips_card_qml.py`; the "noticed" chip and its card (`LoopState.qml`, `NoticedChip.qml`, `NoticedCard.qml`): `tests/test_loop_qml.py`; the keys that give the pill the keyboard (`PillKeys.qml`): `tests/test_pill_keys_qml.py`; the level a volume or brightness key changed (`LevelState.qml`, drawn by `StatusLine.qml`): `tests/test_level_qml.py`; the stone (`share/qml/Bombadil/Stone.qml`, the kit's `Kit.Stone`): `tests/test_stone_qml.py`; the name and voice card (`PersonaCard.qml`): `tests/test_persona_card_qml.py`; the welcome mode of the line (`PillState.qml`, `StatusLine.qml`): `tests/test_welcome_qml.py`; the browser's row (`WheelRow.qml`, and `wheel` in `PillState.qml`): `tests/test_wheel_qml.py` | the `Bar`, `Desk` or `Cards` helper class with a `HARNESS` string (`test_rest_qml` and `test_found_qml` reuse `test_pill_qml`'s `Bar`; `test_welcome_qml`, `test_persona_card_qml` and `test_connect_cards_qml` each define their own, the last with an `Agentd` stand-in for what agentd does with a draft) |
| a shell file that imports `Quickshell` (`shell.qml`, `DeskRails.qml`, `HyprCover.qml`, `Wallpaper.qml`, `Notifications.qml`) | the desktop test: no offscreen test loads the first four (`tests/test_wallpaper.py`, `test_rest_qml.py`, `test_found_qml.py`, `test_notice_qml.py`, `test_desk_drag_qml.py`, `test_welcome_qml.py`, `test_persona_card_qml.py`, `test_connect_cards_qml.py`, `test_today_qml.py`, `test_widgets_card_qml.py`, `test_loop_qml.py` and `test_motion.py` read `shell.qml` or `Wallpaper.qml` as text, and the desktop test checks the wallpaper's pixels and drags a card with a real pointer). `Notifications.qml` is loaded offscreen over a stand-in for Quickshell's notification module in `tests/test_connect_cards_qml.py`, and the name on a real bus is seen in the desktop test and the smoke. `PillKeys.qml` is loaded offscreen over a stand-in for the one type it uses from `Quickshell.Hyprland` in `tests/test_pill_keys_qml.py`, and Hyprland firing its shortcuts is seen only in the smoke | a check in `tests/desktop/driver.py` |
| a token or the look | edit `share/qml/Bombadil/Theme.qml`; `tests/test_theme.py` keeps `shell/DeskTheme.js` equal and `shell/*.qml` free of hex colours and `"white"` and `"black"`; `tests/test_brand.py` for brand files. A changed `bg`, `sunken`, `panel`, `raised` or `border`, or a changed mark, means running `scripts/make-wallpaper.py` again, or `tests/test_wallpaper.py` fails; its tests also read `overlay` and `muted`, which the script does not draw with, as limits | the `THEME` dict from `tests/qml_theme.py` |
| the wallpaper (`share/wallpaper/bombadil.png`, `shell/Wallpaper.qml`) | `tests/test_wallpaper.py`: the picture's pixels against the tokens (PySide6) and `Wallpaper.qml` read as text; the picture is drawn again and compared (`pillow`, `numpy`, `cairosvg`) | `_mean(img, cx, cy)` and `rgb(token)` |
| the ISO profile or installer | the installer's own decisions in `tests/test_installer.py` (127 test functions on 2026-12-25, as sourced functions on temporary folders: what is refused, the plan and the password, the stick found from the kernel command line, the kernel, GRUB's settings, `grub.cfg` and its password screen, `fstab`, `crypttab` and the initramfs, what `install/carry.list` brings and what a refresh keeps, the driver sets it adds or takes out again, what then stays at the image's version, the safe graphics entry, the record, the recovery key and the log; the scripts also pass `shellcheck` there, and 3 tests skip without it) and the plan's checks in `tests/test_installplan.py` (50); static facts in `tests/test_iso_profile.py` (packages, mirror list, the agent's system-prompt rules for installing with `pacman -Syu` and for a replaced kernel, the binds, the Super and Alt+Space shortcuts and the names the bar registers them under, Super+Return opening a terminal that is not the drawer's, and the `layers` animation in the skeleton Hyprland config; the two user units `bombadil-agentd` and `bombadil-shell` restarting on death, the Hyprland start hook importing the environment before it restarts them (and the browser service), `bombadil-setup` and `bin/bombadil` restarting the daemon through systemd; the installer pruning restore points (`NUMBER_LIMIT=30` for the system and `60` for the home folder, no hourly ones, `snapper-cleanup.timer`) and taking the kernel from the copied system before the disk is erased; the stick carrying every file the installer calls; the clock kept right by `systemd-timesyncd`; the image having what remote control runs in; the smoke's numbered key requests, its sign-in gate and its unit-based agentd replacement; its picture checks (the `picture()` function run in bash against a stand-in for os-mcp: three tries at 1, 4 and 12 times the time with a wait for calm between, no second try for a reply in the wrong shape, and the wait for calm placed before the pictures with `calm` defined once); and Mail's: the `thunderbird` package and its policy file, the mail unit and its link, Thunderbird's window rule, the session handing the unit its screen, the mail skill's links, the dev session's scratch mail folder, and connections': `python-mcp` and `python-httpx` in the package list and no `mako` or other notification daemon, the connection service's system unit with the account that `systemd-sysusers` makes from its file and its closed state directory, the browser service's user unit, the build linking the two commands, the connect skill reaching both CLIs, the smoke's connection and notification checks and its ten checks of the browser hands, a dev session starting the connection service on its fake engine before agentd, and the desktop test starting the session bus and the service before agentd); the brain's units and their place in the package's `enable.user` and `enable.system`, and the loop in the PKGBUILD that links the commands into `/usr/bin`, in `tests/test_brain_service.py` (its section "the ISO"), which also runs `bash -n` on `bombadil-smoke` and matches the text `bombadil-brain bombadil-brain-watch; do command -v`; the package in `tests/test_packaging.py` (its `package()` run on a staged tree, its scriptlet and its migrate steps on a fake root with a fake `systemctl`; 43 tests), the home steps that `agentd` runs in `tests/test_homefix.py`, the version line in `tests/test_version.py` and the logic of the VM launchers against stand-ins in `tests/test_vm_harness.py`; the smoke's lines for the browser hands, run word for word against the real browser service and a real headless Chromium, in `tests/test_smoke_hands.py`; booted behaviour as a check in `bombadil-smoke` | `_packages()` in `test_iso_profile.py`; `sh(script, env=...)` (the installer sourced, then your lines) and `shim(dir, name, body)` (a stand-in program that comes first on `PATH`) in `test_installer.py` |
| the quiet console between the boot loader and the desk | `tests/test_boot_console.py` holds the safe graphics entry to the normal one with `nomodeset` added, runs `greetd`'s wait for the graphics driver and the switch that lets an NVIDIA chip turn itself off against made-up `/sys` trees (22 test functions on 2026-12-25), and keeps the kernel parameters in `iso/efiboot/loader/entries/01-bombadil.conf` and `packaging/bombadil/root/etc/default/grub.d/zz-bombadil-console.cfg` equal to the output of `scripts/console-palette.py` (paste that output again when a token it maps changes), the serial smoke entries loud, the installer copying the live `/etc` so the drop-in arrives, greetd keeping Hyprland's start-up text off the console, and `share/hypr/bombadil.lua`'s background opaque | `kernel_options(text)`, `colour_params(options)` |
| anything that needs the real Hyprland: the Super binds, drawers, focus | a check in `bombadil-smoke` | `has_client`, `special_shown`, `active_is` |
| a fact about the kernel or the btrfs layout | a test folder for `tests/vm/btrfs-kernel.sh` | `tests/vm/samples/` |
| generated apps on disk: names, files, running one (`apps.py`) | `tests/test_apps.py` | `test_create_and_list(home)` |
| the browser panel's DevTools client (`browser.py`) | `tests/test_browser.py` | the `Chromium` handler and the `devtools` fixture: a stand-in for Chromium's debugging port |
| app window slots and the rules that place them (`hypr.py`) | `tests/test_hypr.py` | the `Ipc` stand-in, which records the requests and answers `j/monitors` and `j/clients`; its autouse fixture takes the `home` fixture |
| the details drawer's viewer (`pager.py`, `bombadil view`) | `tests/test_pager.py` | `run_page(text, keys)`, which runs the viewer in-process with a key iterator and a size function and returns what it wrote (one separate test uses a pseudo-terminal) |
| Stop and the turn's process scope (`procs.py`) | `tests/test_procs.py` | the tests that start real child processes and check them with `_alive` or `_pids_running` |
| signing in (`signin.py`, `fake_signin.py`) | `tests/test_signin.py`; agentd's side in `tests/test_agentd_signin.py` | the `FakePanel` stand-in browser and the `fake(mode)` fixture |
| `bombadil watch` and `bombadil history` (`watch.py`) | `tests/test_watch.py` | `watch.Renderer().lines(events)` fed event dictionaries; `watch.history_lines()` over a turn log written into the `home` folder |

## The tests of Mail

[Mail](../architecture/mail.md) has the most test files of any piece: 17 `tests/test_mail_*.py` files,
the JavaScript tests of the Thunderbird add-on in `tests/mail/addon/`, and three helpers. They split by
what they need. [The Tests section of the Mail page](../architecture/mail.md#tests) lists them by layer;
this is how to run them from a checkout. Run one file at a time on a busy machine.

| Group | Files | Needs |
|---|---|---|
| Python only | `tests/test_mail_protocol.py`, `test_mail_accounts.py`, `test_mail_text.py`, `test_mail_drafts.py`, `test_mail_store.py`, `test_mail_client.py`, `test_mail_bridge.py`, `test_mail_host.py`, `test_mail_tools.py`, `test_mail_agentd.py`, `test_mail_service.py`, `test_mail_engine.py`, and `test_outbox.py` and `test_notices.py` beside them | nothing but the standard library, `pytest` and `pytest-asyncio`; no Thunderbird, no network, no mail account |
| the add-on's JavaScript | `tests/test_mail_addon.py`, which runs each `tests/mail/addon/*.test.js` with `node --test` (one pytest case per file) | Node 22 or later on `PATH`; the file skips without it. No package install |
| the Mail window | `tests/test_mail_app_backend.py`, `tests/test_mail_app_qml.py`, with `tests/mail_app_lab.py` | PySide6 (`pytest.importorskip("PySide6")` at the top of each) |
| a real Thunderbird | `tests/test_mail_addon_real.py`, `tests/test_mail_e2e_real.py`, and the two tests at the end of `tests/test_mail_engine.py` whose names start `test_a_real_thunderbird` | an unpacked Thunderbird and `dovecot` (the engine's second one needs `Xvfb` and `xwininfo` instead of Dovecot); they skip without them |

What stands in for the real thing in each group:

- The service, `bombadil.mail.service.Service`, runs on the fake engine (`FakeEngine` in
  `src/bombadil/mail/fake.py`: sample mailboxes in memory, a hostile mail among them) over a real Unix
  socket in a temp home. `test_mail_service.py` talks to it with its `Client` and starts it with `Mail`;
  `test_mail_app_backend.py` and `test_mail_app_qml.py` run it with a fake agentd in threads of their own
  (`Lab` in `tests/mail_app_lab.py`).
- Everything that talks to `mail.sock` but is not the service (agentd, the launcher, the CLI, the mail
  tools) is tested against `tests/mail_stub.py`: `StubMail`, the `mail` fixture and `msg()`.
  `test_mail_agentd.py` also has tests against the real service on the fake engine.
- The engine (`src/bombadil/mail/engine.py`) is tested against `tests/mail/fake_thunderbird.py`, a program
  that records how it was started, holds the profile's lock and quits on SIGTERM, with the `make` fixture
  of `tests/test_mail_engine.py`. `BOMBADIL_FAKE_TB` picks its misbehaviour (`crash`, `deaf`, `slow`, `child`,
  `noisy:N`, `quick`, `die:N`).
- The native-messaging host `bin/bombadil-mail-host` is run as the real program in `test_mail_host.py`,
  between a fake service socket and pipes.
- The add-on's modules run in Node against a fake `messenger` and a fake clock (`tests/mail/addon/fake.js`),
  which behave as the lab saw the real Thunderbird behave; `tests/mail/addon/static.test.js` reads the
  add-on's files as text for what they may ask for.

The real-Thunderbird tests start a real Thunderbird 157 hidden, on a profile of their own, with the
shipped add-on installed, the real host, and the lab's mail server (`tests/mail/lab/mailserver.py`: a
local Dovecot and an SMTP sink on 127.0.0.1, seeded from `tests/mail/lab/seed`). Everything lives in a
temp directory with its own `HOME`, and the process group is killed at the end of every test. To run
them:

```sh
tests/mail/lab/fetch-thunderbird.sh          # once: unpacks Thunderbird 157 under ~/.cache/bombadil-lab
pytest tests/test_mail_addon_real.py         # the add-on against the real Thunderbird
BOMBADIL_TEST_THUNDERBIRD=/path/to/thunderbird pytest tests/test_mail_e2e_real.py    # the whole chain
```

The tests look for the binary in `BOMBADIL_TEST_THUNDERBIRD`, else in
`~/.cache/bombadil-lab/thunderbird-157.0/thunderbird`. `BOMBADIL_LAB_CACHE` moves the cache that
`fetch-thunderbird.sh` fills (and `TB_VERSION` picks another release), but the tests do not read it: set
`BOMBADIL_TEST_THUNDERBIRD` when you move it. The two tests in `test_mail_engine.py` call the real
Thunderbird with every HTTP and HTTPS request going to a proxy on the same computer that refuses it.

`tests/mail/lab/` is not a test suite: it holds the question scripts (`q1_*.py` to `q5_*.py`), the lab's
helpers and `FINDINGS.md`, the record of what a real Thunderbird 157 did, which the design of Mail rests on.
Pytest does not collect it. The mail checks of the desktop test and the ISO smoke run on the fake engine
(see [How it works](#how-it-works)); the contract all of this holds the code to is
[docs/MAIL.md](../MAIL.md).

## Run a dev session against a checkout

`scripts/dev-session.sh` runs agentd, the mail service, the connection service and the bar from the checkout on an
existing Hyprland desktop:

1. puts `bin/` first on `PATH`, so `bombadil` and `bombadil-shell` resolve to the checkout;
2. sets `BOMBADIL_PROVIDER` to `fake` unless it is already set, and `BOMBADIL_SHARE` to `share/`. Where an
   `agentd` already answers on the runtime folder's socket (a Bombadil you also use), a second one there would be
   refused, so it sets `BOMBADIL_SOCKET` to a socket in a scratch folder from `mktemp -d` and prints it; where none
   answers, the socket stays where it is, so `bombadil` in another terminal reaches the session. A
   `BOMBADIL_SOCKET` you set to another path is kept;
3. unless `BOMBADIL_MAIL_ENGINE` is set to something other than `fake`, runs Mail on its fake engine
   (sample mailboxes, no Thunderbird, no account) in a scratch folder from `mktemp -d`: it sets
   `BOMBADIL_MAIL_ENGINE=fake` and points `BOMBADIL_MAIL_DB`, `BOMBADIL_MAIL_FILES`, `BOMBADIL_PRESS_LOG`
   and `BOMBADIL_MAIL_SOCKET` into it, so nothing lands in the mail of a Bombadil you also use, and agentd,
   the launcher and `bombadil mail` talk to the fake service and not to a real one in the runtime folder;
4. unless `BOMBADIL_CONNECT_ENGINE` is set to something other than `fake`, runs connections on their fake
   engine (an invented workspace with sample messages, and sample tasks; no account, no key) in a second
   scratch folder: it sets `BOMBADIL_CONNECT_ENGINE=fake` and points `BOMBADIL_CONNECT_SOCKET` and
   `BOMBADIL_CONNECT_STATE` (a folder of mode 0700) into it, and `BOMBADIL_CONNECT_UIDS` to your own user id
   unless you set it, so the service lets in only the user who runs the session. With another value of the
   engine variable no service starts, and agentd looks for the system unit's socket;
5. starts `bin/bombadil-connect` (when it is on the fake engine) first, so that agentd's first look at it finds
   it, then `bin/agentd` and `bin/bombadil-mail`, in the background, waits half a second, and runs
   `bombadil-shell` in the foreground; leaving it kills them and removes the scratch folders.

```sh
scripts/dev-session.sh                          # fake provider: the bar echoes what you type
BOMBADIL_PROVIDER=claude scripts/dev-session.sh # the real CLI, which must be signed in
BOMBADIL_MAIL_ENGINE=thunderbird scripts/dev-session.sh   # the real mail service, on the real state
BOMBADIL_CONNECT_ENGINE=real scripts/dev-session.sh       # no connection service of its own: the system unit's, if one runs
```

Mail and connections are the two things the script isolates
(`test_a_dev_session_keeps_all_of_its_mail_in_its_scratch_folder_the_socket_too` and
`test_a_dev_session_runs_connections_on_the_fake_engine_in_its_scratch_folder_the_socket_too` in
`tests/test_iso_profile.py` pin the paths, and the second the order: the connection service before agentd;
`test_a_dev_session_takes_a_socket_of_its_own_only_where_an_agentd_already_answers` there covers the socket).
Without overrides a dev session uses the real state
folder (`$XDG_STATE_HOME/bombadil`, else `~/.local/state/bombadil`: the turn log, desk file, `proposals.json`, `brain.db` and the loop's counts in `loop/`),
the real config folder (`$XDG_CONFIG_HOME/bombadil`, else `~/.config/bombadil`), `~/Apps` and
`$XDG_RUNTIME_DIR/bombadil/agentd.sock` (step 2 says when the socket is elsewhere).
Point those elsewhere with the variables in `src/bombadil/paths.py`:

```sh
t=$(mktemp -d /tmp/bd.XXXX)       # keep it short: a Unix socket path holds about 108 bytes
BOMBADIL_RUNTIME=$t/run BOMBADIL_SOCKET=$t/run/agentd.sock \
BOMBADIL_STATE=$t/state BOMBADIL_CONFIG=$t/config BOMBADIL_APPS=$t/Apps \
  scripts/dev-session.sh
```

`BOMBADIL_SOCKET` is needed as well as `BOMBADIL_RUNTIME`. Only the Python side reads
`BOMBADIL_RUNTIME` (`paths.runtime_dir`); the bar reads `BOMBADIL_SOCKET` and, without it,
`$XDG_RUNTIME_DIR/bombadil/agentd.sock` (`shell/shell.qml`). With the runtime folder alone, agentd
listens in `$t/run` while the bar looks at the real socket path, and stays offline or attaches to a real
agentd. `BOMBADIL_SOCKET` alone moves the socket but leaves `app-placements.json` and its lock
(`hypr.py`), which also live in the runtime folder, in the real one.

A deep scratch path fails with `OSError: AF_UNIX path too long`. The header of the script says "no
snapshots", but that is true only on a machine without a snapper `root` configuration:
`Snapshots.available` is true when `snapper` is on `PATH` and `/etc/snapper/configs/root` exists
(`src/bombadil/snapshots.py`), and then every turn takes a restore point through `sudo snapper`. To
rule that out, put `snapshots = false` in `$BOMBADIL_CONFIG/config.toml`.

The script starts neither of the brain's two processes. `bin/bombadil-brain` is the user service that
keeps `brain.db`, and `bin/bombadil-brain-watch` is the root watcher, which wants a btrfs mount (or
`--path DIR` to watch the filesystem holding a directory, for development). `bombadil brain status`
answers "The brain is not running yet." without the service. How the brain works is in
[brain](../architecture/brain.md).

Nor does it start the browser service: `bin/bombadil-browserd` runs it from a checkout, as `bin/bombadil-mail`
does Mail, and it answers on `$BOMBADIL_RUNTIME/browserd.sock`. Without it the agent's browser tools answer "The
browser service is not running." Start it from the session, so that it has the session's display and its
`HYPRLAND_INSTANCE_SIGNATURE`: without the second it cannot ask where the mouse is, and it then goes by what the
page sees of the mouse alone. How connections work is in
[Connect](../architecture/connect.md), and the contract is [docs/CONNECT.md](../CONNECT.md).

Coding sessions start from the pill in a dev session (`claude <project>`, `codex <project>` or `shell
<project>`, in the subfolders of `$BOMBADIL_PROJECTS`, default `~/Projects`) when `zellij` and `foot` are
installed; `bin/` first on `PATH` is what lets the tools find `bombadil-signal`. Their dots move only on a
machine that has the managed hook files (`/etc/claude-code/managed-settings.d/50-bombadil.json`,
`/etc/codex/requirements.toml` and `/etc/codex/config.toml`), which a checkout does not install: without
them the tool runs, but nothing tells agentd when a turn starts, when a question waits or when a turn is done; only
the wrapper's report of how the tool ended gets through. How they work is in
[coding sessions](../architecture/coding-sessions.md).

### Without a display

The Python parts need no desktop. This was run on 2026-11-08 in the container with the paths pointed
at a scratch folder as above (agentd created its runtime folder itself):

```sh
BOMBADIL_PROVIDER=fake bin/agentd &      # prints "agentd: fake on <socket>"
bin/bombadil ask "hello"                 # echo: hello
bin/bombadil status                      # {"type": "status", ..., "provider": "fake", "snapshots": false, ...}
bin/bombadil stop                        # ends a running turn and what it started; agentd keeps running
kill %1                                  # stops agentd (in an interactive shell; otherwise kill its pid)
```

Other `bin/bombadil` commands help in a dev session (the docstring of `bin/bombadil` lists them all):
`watch [--file F] [--follow]` shows every step, command and output of the last or a given turn, `history`
lists recent turns and launcher actions, `undo` takes back the last turn (its files at once, the system at the next restart) and `redo` takes that back, through `agentd` when it
listens (without a snapper `root` configuration `undo` answers that undo is off here), `pill` gives the pill the keyboard (a tap on Super and Alt+Space do that inside the bar, so the key reaches the
pill at once; the command is for scripts and for a session without Hyprland), `terminal` opens a terminal on the
desktop, not inside the drawer that shows (what Super+Return runs), `snapshot [--hook]` takes a restore point at once
(`--hook` is for a Claude Code hook), `remote [status|url|show|stop]` lets claude.ai/code or the Claude app steer a
Claude Code session on this computer, `brain [status|why|find|focus|rebuild]` asks the brain, `mail [status|accounts|add|remove|views|list|show]`
asks the mail service (nothing sends from the command line), and `dev [list|next|why KEY|run KEY]` lists the
coding sessions and what each is doing, brings the next one waiting for you to the front, shows the last screen
of one that stopped and, inside a session's pane, runs its tool. `autopilot [list|show|pause|resume|stop|run NAME]` shows what runs on
its own and changes it, `autopilot hold` and `autopilot release` hold all of it but what only speaks and let it go on, `loop [asks|status|replay|report|forget|probe]` and `doctor [--live]` read what [the loop](../loop/cli.md) counted and found,
and `version` needs no daemon. `ask` exits 75 instead of waiting when the
AI rests (out of plan, or paused).

`bombadil-os-mcp` speaks JSON-RPC on standard input and output, so its catalogue can be listed the way
the smoke test's `os-mcp-lists-tools` check does:

```sh
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' \
              '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | bin/bombadil-os-mcp
```

On 2026-12-25 it listed 50 tools (51 with `later`, on the branch that adds several tasks; 31 on 2026-11-12, before promises, routines, `asks`, `calendar`, the
browser hands and the memory, and 26 before the connection tools): `show_panel`, `hide_panel`, `screenshot`,
`snapshot`, `list_snapshots`, `rollback`, `notify`, `desk`, `job`, `asks`,
`promise`, `set_watcher`, `set_routine`, `autopilot`, `remember`, `forget`, `unfinished`, `finished`,
`holding`, `show_card`, `system_map`, `mail_search`,
`mail_read`, `mail_mark`, `mail_draft`, `mail_show`, `messages_unread`, `message_thread`, `tasks_waiting`,
`calendar`, `connections`, `propose`, `browser_open`, `browser_look`, `browser_click`, `browser_type`, `browser_key`,
`browser_scroll`, `browser_read`, `browser_hand_over`, `app_guide`, `create_app`, `check_app`, `open_app`, `show_app`, `hide_app`,
`close_app`, `app_status`, `list_apps` and `app_template`. The tools themselves are described in
[os-mcp](../architecture/os-mcp.md), the eight connection tools (`messages_unread` to `connect_key`) in
[Connect](../architecture/connect.md), and the nine browser tools (`browser_open` to `browser_wait`) in
[Browser hands](../architecture/browser-hands.md).

### The fake provider

`providers.Fake` (`src/bombadil/providers.py`, registered as `PROVIDERS["fake"]`) is for tests and
for running the shell without any provider.

| Behaviour | Detail |
|---|---|
| command | runs `cat`; agentd writes the prompt to its standard input. `BOMBADIL_FAKE_PROVIDER` names another program, but it is read once, when `providers` is imported (`Fake.binary` is a class attribute), so a test that sets the variable changes nothing: it sets `providers.Fake.binary` |
| events | each output line becomes a `text` event `echo: <line>`; the final `result` is `echo: <all lines joined by a space>` |
| installed | always true |
| signing in | by default it is always signed in. With `BOMBADIL_FAKE_SIGNIN` set to `auto`, `manual`, `never` or `fail`, it needs signing in through `src/bombadil/fake_signin.py`, a stand-in login on localhost; signed in means `$HOME/.fake-signin` exists |
| `FAKE_SIGNIN_DELAY` | seconds the fake sign-in page shows before it moves on (default 2) |
| `BOMBADIL_FAKE_SIGNIN_HOST` | a `host:port` the reachability check tries; an unreachable one plays "no internet" |
| `BOMBADIL_SIGNIN_TIMEOUT` | seconds agentd waits on a sign-in page (default 600, `src/bombadil/signin.py`) |
| the brain's descriptions | `Fake` has no `describe_command`, so the brain's one-line descriptions need `claude` or `codex` |

A running agentd reaches `fake` only through the `BOMBADIL_PROVIDER` environment variable.
`config.load()` accepts only `claude` and `codex` from `config.toml` (`PROVIDERS` in
`src/bombadil/config.py`) and raises `ValueError` for anything else (`test_unknown_provider_rejected`
pins this for `gemini`). `BOMBADIL_PROVIDER` also counts as "the user chose", so the first-run
provider picker does not appear.

## The desktop test

`tests/desktop/run.sh` runs the real bar, agentd and Claude Code CLI in a headless sway session
inside Docker, drives them with key presses, and checks timings, events and pixels. It covers what
runs without Hyprland; the Super binds and how Hyprland focuses the drawer need a real session, which
is the ISO smoke. After the driver the same container runs the idle watch ([below](#the-idle-watch)).

```sh
CLAUDE_BIN=/path/to/claude tests/desktop/run.sh     # defaults to `command -v claude`
```

| Part | What it does |
|---|---|
| `tests/desktop/run.sh` | builds the image `bombadil-desktop-test:<the first 12 hex digits of the Dockerfile's sha256>` if it is missing, so a changed Dockerfile builds a new image and the run does not use a stale one that lacks a tool (`zellij` and `git` for the coding-sessions section, `wl-clipboard` for the connections section); mounts the checkout at `/repo` and `tests/desktop` at `/e2e` (both read-only), the output folder at `/out` and the `claude` binary at `/opt/claude` (read-only); passes if `driver.log` contains `DONE pass=N fail=0` and `idle.log` contains `IDLE-DONE pass=N fail=0`. `OUT` (default `out/desktop`) is deleted first |
| `tests/desktop/Dockerfile` | Arch with `quickshell`, `sway`, `hyprland`, `foot`, `zellij`, `git`, `grim`, `wtype`, `wl-clipboard`, `pyside6`, `inter-font` and the Qt 6 modules the shell imports (the coding-sessions section needs `zellij` and `git`, and the connections section reads the clipboard with `wl-paste`) |
| `tests/desktop/inside.sh` | in the container, creates an ordinary user with passwordless sudo (as Bombadil's), installs the ISO's managed Claude Code settings (`50-bombadil.json`, the hooks) in `/etc/claude-code/managed-settings.d`, copies sway so it drops its file capability, runs the driver as that user and then `idle.py` as the same user |
| `tests/desktop/driver.py` | starts the scripted API, sway, a session bus (`dbus-daemon`), the connection service (`bin/bombadil-connect`, on its fake engine), agentd and `bin/bombadil-shell` (and, for their sections, `bin/bombadil-mail` on the fake engine, the virtual pointer, and a project folder with one commit for the coding sessions); types with `wtype`, summons the pill with `bombadil pill`, screenshots with `grim`, reads pixels with PySide6's `QImage`, listens on the agentd socket; prints `PASS` or `FAIL` for each `check(...)` and ends with `DONE pass=N fail=M`, and writes a screenshot for each `shot(...)` (the first, `00-resting`, is taken again until the wallpaper has loaded). It sets `BOMBADIL_BAR_INJECT=1` and `BOMBADIL_VITALS=0` for the bar and agentd, and `BOMBADIL_TIPS=0` until its section on Tips, the last but one, which starts agentd again with Tips on, and gives every process `BOMBADIL_CONNECT_ENGINE=fake`, `BOMBADIL_CONNECT_UIDS=0-65535` (a container's user is outside the service's default range of 1000 to 59999), a socket and a state folder of the connection service in the run's own folders, and the session bus's address |
| `tests/desktop/idle.py` | the idle watch, run after the driver: its own sway, agentd, brain and bar left alone in four quiet scenes ([The idle watch](#the-idle-watch)); prints `IDLE-DONE pass=N fail=M` last |
| `tests/desktop/fake_api.py` | a scripted Anthropic Messages API, started by the driver on port 18555, that answers by keyword in the newest prompt (below) |
| `tests/desktop/pointer.py` | a wlroots virtual pointer (`zwlr_virtual_pointer_v1`, spoken on the Wayland wire with the standard library only), because the test session has no pointer. It reads one word per line on standard input, `move X Y`, `press`, `release` or `quit`, and answers `ok` when the compositor has taken it. `EXTENT` is the output's size (default `1280x800`) |
| `tests/desktop/bin/claude` | first on `PATH`: runs the real binary with `ANTHROPIC_BASE_URL` pointing at the scripted API, a fake key (a fake claude.ai token while the driver keeps `~/.e2e-claude-ai`, which the out-of-plan section needs) and telemetry off |

The scripted API answers by keyword. The branches are tried in this order and the first keyword found
in the last paragraph of the newest user prompt wins, so a prompt for another branch must not contain an
earlier branch's keyword. The `ask me` branch is not a keyword test: it matches only when that whole
paragraph is exactly `ask me`.

| Prompt contains | Script |
|---|---|
| `route` | a two-step plan (`TaskCreate` twice, `TaskUpdate`) with a six-second `Bash` step each, so the desk can be looked at |
| `ffmpeg` | thinking, then `sudo pacman -S --noconfirm --print ffmpeg; sleep 4` |
| `password` | a streamed `create_app` call for a Passwords app |
| `docker` | `sudo sh -c 'echo installing docker; sleep 120'`, for Stop to end |
| `answer priya` (tried after `docker` and before `ask me`) | the connection tools: a `messages_unread` call; once it has a result, a `propose` call of kind `slack_reply` whose target is the message ref found in that result and whose content is "Yes, the 14th works for us."; after that result, the text "The reply is ready. Sending is yours." |
| `ask me` (the whole prompt, exactly; tried after `answer priya` and before `vpn`) | an `AskUserQuestion` call ("Run the migration on the local database?", with the options Yes and No), for a coding session's question; after its result, the text "Migrated the local database." |
| `vpn` | a slowly streamed `show_card` call (a four-box chain) |
| `joke` | text only |
| `haiku` | text only; while the driver has set a limit (`POST /__control` with `{"limit": {"reset": <epoch>}}`) the API refuses it with the 429 that a used-up claude.ai plan gets |
| anything else | `OK.` |

What the checks cover, grouped by area, not in the order the driver runs them (the wallpaper's ground
is checked first and the name and voice card right after it, the Away section comes after dragging, the one on a routine and the section on keeping a widget after it, and the sections on connections, on the day, on a picture of the user's own,
on coding sessions, on Tips and on the loop come last, in that order, after the QML check; the launcher
timing runs after the app turn, `!uname -sr` after Stop, and the picture word after the pictures):

| Area | Examples |
|---|---|
| connection and stone | the bar connects to agentd; the stone is green at rest and not green while a turn runs; it is amber while one or two sessions wait for you, and still once they are answered or nothing waits |
| wallpaper, standard | at rest the desk's corners are the wallpaper's ground and not sway's colour, the middle is lit, the stone lies faintly in it and nothing is orange |
| wallpaper, a picture of your own | the shell is started again with the file that fresh installs ship (comments only), which shows the standard picture; then a first path in `~/.config/bombadil/wallpaper` is noticed with no restart and the picture is dimmed toward the ground; adding a line changes it (the last line that is not a comment wins); a white picture is no brighter than 115 on any channel; a file replaced by renaming another over it is noticed; a picture that will not load, or an image written into the file, falls back to the standard one; taking the file away brings it back; the log says once that the file holds a path, and the second shell logs no QML error but the one for the missing file |
| the name and voice card | with no `persona.toml`, the card is asked when sign-in is ready: it is on the screen (the driver counts light pixels above the pill in a screenshot), the defaults are written (the voice Merry) and this login counts as greeted (the `greeted` marker in the runtime folder); a typed name and Enter save the name with no summon first; the first hello is logged as a boot row that said something, and the ledger has the day it began; the word `voice` answers locally and reopens the card, and Down then Enter picks the Plain voice and keeps the name; the system prompt of the next model turn carries the name and voice (the `persona` field of `api-requests.jsonl`) |
| speed | `turn_start` within 200 ms of Enter; a launcher word answered in under 0.5 s |
| a turn | the step reads "Installing ffmpeg", marked system, with the exact command; the turn ends changed, with a summary |
| an app | the line counts lines while a `create_app` call streams; the Passwords window opens |
| no model | `quit passwords`, a name typed and opened with Tab, `!uname -sr`, a picture word, and a question about the machine cause no API request |
| the model | the turns so far asked for a `claude-sonnet-` model (the `sonnet` alias, resolved by the CLI); `use opus` and `use sonnet` answer at once with no API request, and the next turn asks for a `claude-opus-` and then a `claude-sonnet-` model (the `model` field of `api-requests.jsonl`) |
| Stop and queue | a second prompt waits as a chip; Esc stops the turn and says what it stopped; no `sleep 120` is left, the root one included; the queued prompt then runs |
| undo and details | undo answers plainly without restore points; the details drawer opens, takes the keyboard, and closes by Esc, by Details again and by Esc in the pill; a clicked file opens in the viewer |
| pictures | a `show_card` call streams into the bar as `partial` cards that the finished card replaces under the same id; Esc puts it away; with a window sharing the stage, a picture asked for is drawn about 560 px wide, wider than the 360 px pill (the driver counts the bar's pixels just inside and just outside its two edges on the 1280 px screen) |
| the desk | Now lists a two-step plan in a 300 px slot; a window over it folds it to a strip and the pill narrows to 360 px; the `desk` word folds and unfolds every card; Needs you cannot be hidden; Watching and Needs you show injected jobs and coding sessions; one waiting session gets no card, and the stone is amber with the face `needs`; with nothing counting or waiting both cards leave |
| the Machine card | agentd's `machine` message, injected: the card is up on the right rail with memory (in three parts), the disk, the processor and the network, draws amber for the lines crossed, and leaves when the machine says all is back |
| keeping a widget | `widgets` opens the Widgets card above the pill with no model call, and it lists Now, Watching, Needs you, Away, Machine and Tips with what each can be; Esc puts it away; `keep machine` keeps Machine on the desk (`desk.toml` gains `kept = ["machine"]`) and a kept widget alone puts no card on the desk, the card comes with the machine message, in full on the right rail, calm (memory, the disk and the processor as meters, no amber and no red), with no chip beside the pill; `hide machine` says it is no longer kept and it still comes up when something needs a look; hiding it again puts it away, and `show machine` brings it back, the desk as it was |
| Tips | agentd sends the card with the first Start-here tip, and the card is up in full on the right rail (300 by 290) with its title, its line, the button's words and a neutral header; the arrows and the x show only with the pointer on the card; the button sends the tip's exact words to agentd, which gives them to the pill as a tip's, and nothing runs on a press; the person's own Enter sends them as the ask, the tip is counted as tried in `tips.json`, and 12 s after that turn ends the card turns to the next tip; the x puts Tips away and the line says the way back; the word `tips` opens the Tips app as a window with no model call, and does not bring the card back; `keep tips` keeps it; a press on the card's picture opens the app on that tip, with nothing run; the Tips card raised no QML error |
| out of plan (the AI at rest) | the scripted API refuses the haiku ask with a 429 and the real CLI says its own limit notice: the machine rests, the ask waits as a chip that says when, launcher words and `!` commands still run, nothing more is sent to the API, the stone is a grey hollow, and the AI card says when Claude is back. Then the same ask runs again once the plan is back, by `resume the ai`, by the clock, and for a CLI in retry mode that agentd ends and puts away; `pause claude` rests the same way with no time |
| the finder | while the AI rests, a sentence that names an app, a launcher word or a past ask is kept as a chip and agentd sends one `found` message with up to three matches, with no model; a press opens one (an app, or the steps of a past turn in the Details drawer) and lets the kept ask go; a launcher word, a `!` command and an app's own ask are not looked for |
| dragging | a card dragged by its title with the virtual pointer moves to the other rail's first place, and `desk.toml` keeps it; held over the row it would fold alone, and dropped there it is a strip; a chip dragged back into a rail is a card again; a card let go where nothing can be dropped stays; the shell puts the pointer where it is on the screen from each window's own coordinates |
| a routine | `run` and a routine's name runs it as a turn called by its title, with no model (its unit is written by hand, since the container has no systemd); how it went is kept beside it; the Away card names it; `autopilot` lists it under Routines with Pause and Stop; the chip of what a turn kept (an injected turn, in the section on Mail's notices) stands beside the closing line with Stop and slides away by itself |
| the Away card | `show away` answers "Here is what happened while you were away." with no model; the card is up in full on the right rail; its rows run what failed first, then what went well, with a reason line; a failure is drawn red and what went well green; a tap on the card puts it away and nothing reaches the model; asked again, it says nothing happened; the person's next ask puts it away; an injected card of five rows draws three colours, buttons on the rows that have one and a chip that says "back · 7 things"; an empty one takes the card away |
| coding sessions | `claude spike` starts the unchanged Claude Code ("Started claude on Spike.") in its own window, of class `bombadil-session-spike-claude`, with no zellij bars; its hooks move its dot (working, then done) and the project's chip shows above the pill's left end (`dev chips`); Shift+Enter makes a newline and sends nothing; closing the window leaves the session running, and its name brings it back mid-sentence; a second session gets its own copy under `~/Projects/.work`, and its question lights its dot, becomes the pill's line and makes the stone knock; Tab from the empty pill goes to it; sessions outlive an agentd restart; `end reviewer` ends it and keeps its copy |
| Mail notices | an injected notice takes the idle line with its Reply and Open chips, a warning stays ahead of newer news, agentd ending them clears the line; new mail from the fake mail service (`bin/bombadil-mail`) reaches the bar as a notice, and a dismissal reaches agentd; a bar not started with `BOMBADIL_BAR_INJECT=1` takes no injected notice and still takes the other kinds |
| connections | the bar owns the notification name on the container's session bus and nothing else does; a notification posted there the way a web page's is (`busctl`) becomes a notice with Reply and Open, and Reply opens a card of it with a box that takes the keys and a Copy and open button (the words go to the clipboard, read with `wl-paste`, and agentd is told to invoke the notification; no draft, no send); a message said to the service (`fake_inject`) reaches the bar as a notice, and Reply opens the message card with an empty draft of the person's own, not lit; typed words light the button only once agentd has the draft and the card has drawn it; one click on Send is one press and the receipt is a notice that says where it went, and a second click sends nothing; the next card opens with an empty box, and the look at the box finds words when there are some; the words `unread` and `connections` open list cards, the second with no token or key on it; the real CLI, against the scripted API's `answer priya` and the real os-mcp server, reads the messages and its draft arrives as a card of its own, lit for the person's press and sent by nothing but that click, with no message text in the turn log; a task card built the way agentd builds one is drawn with its comment box and no lit button; the shell logged no QML error while all this was on screen |
| the day | on the same fake engine: `today` with no calendar asks which one to connect, with its three buttons on the line at once; Tab and Enter press one of them; a copied private link connects the calendar and is in nothing that agentd says to the bar; `today` draws the day as a card, with Join on the calls; a line before a meeting has the minutes, the service, Join and Brief me (its time is marked as come by hand); Enter on Join opens the call in a window of its own (a stand-in for Chromium writes down what it was asked) and the line goes; `autopilot` lists the meeting lines with Pause and no Stop |
| the loop | nothing waits before anything was asked three times; three asks for one app on three days, written to the turn log as earlier turns, put one offer in the "noticed" chip, in the person's own words, with how often and what would happen; a click on the chip keeps the card up; a press on the offer writes the word to `words.toml` and an `improve` row with its undo to the turn log, and the chip leaves once nothing waits |
| QML errors | the shell logged no QML error (Quickshell logs one as a warning and carries on, so no other check would notice); the wallpaper section and the connections section do the same for the shell each starts again |

Outputs land in `out/desktop/`: `driver.log`, `results.json` (checks and timings), `events.jsonl`
(every event agentd sent), `api-requests.jsonl` (one line per model request, with `n`, `model`, `first`,
`after_tool`, `persona` (true when the system prompt holds "The user goes by"), `prompts`, `refused` and `shape`), a log per process (`quickshell.log`,
`quickshell-wallpaper.log` for the shell that the wallpaper section starts again,
`quickshell-plain.log` for the bar that the Mail section starts without `BOMBADIL_BAR_INJECT`, and
`quickshell-connect.log` for the bar of the connections section; the session bus and the connection service write
`dbus.log` and `connect.log`), the idle watch's `idle.log`, `idle-wayland-trace.log` and one `idle-<process>.log` for each process it starts, and the screenshots. The shell exposes nine hooks for the driver through Quickshell IPC, in `shell/shell.qml`:
`quickshell ipc -p shell/shell.qml call desk state` (what the desk is showing), `... desk cover
'{"windows": [...]}'` for stand-in windows, `... desk inject '<message>'` to feed the shell a message as
agentd would (the `away` message among them), `... line state` (what the line above the pill is saying,
notices included, which the ISO smoke reads too), `... dev chips` (where the project chip sits: `visible`,
`x`, `y`, `width`, `height`, `pillX`, `pillY` and `pillWidth`), `... loop state` (what the "noticed" chip and its card show) and
`... loop chip <screen>`, `loop press <id>` and `loop notNow <id>` (the taps on them). A sixth, `level`, is for `bombadil-key`, which
calls `level show` when a key changed the volume or the light; the ISO smoke reads `level state`. `desk inject` refuses a notice message, the end of one, and a `wheel` message (whose the browser is) unless the bar was
started with `BOMBADIL_BAR_INJECT=1`, which no session of the image sets, and the loop's three taps do nothing without it, because
what the bar sends counts as the person's own press; the other kinds go in as before.

Run on 2026-12-25 with the day, the loop, the routines, the updates, the laptop's keys and the memory in and before the browser hands and the idle watch's fourth scene: 299 checks and the
idle watch's 7 passed in about twelve minutes. The container
it ran in had Docker installed and no daemon running; as root, `dockerd &` was enough. Behind a proxy with a
certificate of its own, build the image first from a copy of the Dockerfile that adds the certificate, under the
name `run.sh` looks for (`bombadil-desktop-test:` and the first 12 digits of the Dockerfile's sha256).

Not run on 2026-11-08, 2026-11-09 or 2026-11-12: no Docker daemon was running. The scripts pass `bash -n`, the
Python files, `tests/desktop/idle.py` among them, parse, and `fake_api.py` was started on its own on 2026-11-09 and answered a streamed request
for the prompt `ask me` with the `AskUserQuestion` call, `Migrated the local database.` after its result, and
`OK.` for a longer prompt that only contains those words. It was started again on 2026-11-09 at `f0485c2` and logged `persona` true for a streamed request whose system prompt held "The user goes by" and false for one whose system prompt did not. It was started again on 2026-11-09 at `24c836c` and answered a
streamed request for `answer priya` with the `messages_unread` call and, once a result held a message ref, the
`propose` call for that ref with the words "Yes, the 14th works for us."; the driver's section on connections was read and
not run. On 2026-11-08 it had answered a streamed request
for "tell me a joke" and a `count_tokens` call, and logged the request with its `model`.

### The idle watch

`tests/desktop/idle.py` runs in the same container after the driver (`tests/desktop/inside.sh`), as the same ordinary
user, and starts a stack of its own: headless sway, agentd, the brain and the bar. A session that is doing nothing must
cost close to nothing, on a laptop's battery as much as in a virtual machine, so it leaves the stack alone in four
quiet scenes and checks two things in each: the share of one core that the bar, agentd and the brain use together (read
from `/proc`), and how often the bar tells the compositor that it drew a frame (the `commit` requests in
`WAYLAND_DEBUG=client`). The second is the sharper. A bar that redraws once a second costs a hundredth of a core under
sway and several cores on a machine whose compositor draws in software, and the number of commits is the same on both.
The scenes are the sign-in line alone, a need standing for the person (a coding session that asked: the stone knocks for
9.6 s and then rests, with one beat of 1.6 s every five minutes, `cueMs` and `remindMs` in
`share/qml/Bombadil/Stone.qml`), a job on the desk with a window on the stage, and the browser being the person's (the row
"You have the browser", which can stand for half an hour). Each scene gets `IDLE_SETTLE` seconds
(30) from the start of the bar to the first sample and is sampled for `IDLE_WINDOW` seconds (20); the bar, agentd and
the brain together must stay under `IDLE_CORE_PERCENT` (10) percent of one core, and no window of the bar may commit more than
`IDLE_COMMITS_PER_SECOND` (0.25) a second. The script takes `QT_WAYLAND_FRAME_CALLBACK_TIMEOUT` out of its
environment, so the 2000 ms that `bin/bombadil-shell` sets (Qt waits 100 ms for a compositor to answer a frame) is part
of what is tested. It prints `PASS` or `FAIL` for each check, ten in all (two for each scene, and one each that the sign-in line and the browser's row are
up before they are measured), and `IDLE-DONE pass=N fail=M` last;
`tests/desktop/run.sh` looks for that line. [IDLE-COST.md](../IDLE-COST.md) holds the rules and the causes that were
found in a virtual machine, and [idle cost](../architecture/idle-cost.md#the-watch) says how the watch works. A feature
with a state that can last (a long job, a waiting question) gets a scene of its own in `idle.py`. The smoke's `idle-cpu`
check is the same idea on the booted image ([The ISO smoke](#the-iso-smoke)).

## The ISO smoke

`packaging/bombadil/root/usr/bin/bombadil-smoke` is a shell script that checks a booted machine and
prints one `BOMBADIL-SMOKE:` line per event to `/dev/console`. `bombadil-smoke.service` runs it
after `greetd` when the kernel command line contains `bombadil.smoke`
(`ConditionKernelCommandLine`). The word, or its value, picks the mode. This page keeps the layer's
place among the others, what it needs and how to run it, and the recipe for [adding a
check](#add-a-smoke-check). [Testing the whole system in a VM](vm-testing.md) holds the host side
(`scripts/test-vm.sh`), the serial protocol between the guest and the host, the traps and what to do when
a check fails, and [the smoke test](../architecture/iso-and-install.md#the-smoke-test) holds the catalogue
of checks, with their names and what each proves. They are not repeated here.

| Kernel argument | Mode | What runs | Boot entry (`iso/efiboot/loader/entries/`) |
|---|---|---|---|
| `bombadil.smoke` | live | the common checks (among them a shell coding session, the mail unit checks and the checks of the connection and browser services), then the mail checks on the fake engine, then the notification checks and the connection service on its fake engine, then the sign-in checks (the name and voice card's among them), then `idle-cpu`, the `package-*` and the `laptop-*` checks, then the driver sets, a volume key and the lock, then the loop's checks (`loop-*`) and the package's (`package-*`), which every mode runs, then power off | `02-bombadil-serial.conf` |
| `bombadil.smoke=install` | install | the same, then `bombadil-install /dev/vda --yes` (after a check that it refuses the USB stick it started from, when there is one) with the next boot's kernel argument set to `bombadil.smoke=undo` through `BOMBADIL_INSTALL_CMDLINE` | `03-bombadil-install-test.conf` (erases `/dev/vda` without asking) |
| `bombadil.smoke=install-encrypted` | install-encrypted | the common checks, the mail checks and the notification checks, but not the sign-in checks; then a planned install with a password (`bombadil-install --plan` with the password on a file descriptor, a host name, a time zone and a carry list, and GRUB's output on the serial line too), with a sign-in on the stick to see what the carry list brings, and with NVIDIA's driver from the stick when the ISO has it (`BOMBADIL_DRIVERS=nvidia`); the next boot's argument is `bombadil.smoke=undo` | `04-bombadil-install-encrypted-test.conf` (erases `/dev/vda` without asking) |
| `bombadil.smoke=refresh` | refresh, on a disk an older Bombadil installed | the common checks, the mail and notification checks, then a marker, a sign-in and a project planted in the old home folder and a host name and a marker in the old system, then `bombadil-install --refresh /dev/vda --yes` with the next boot's argument set to `bombadil.smoke=refreshed` | `05-bombadil-refresh-test.conf` (writes `/dev/vda` without asking) |
| `bombadil.smoke=refreshed` | refreshed, on the refreshed disk | the common checks, the mail and notification checks, the layout checks, the refresh checks (the home folder, the sign-in, the owner of the home, the computer's name, the new system, the old one kept aside with its restore points, and the record), then `bombadil-rollback refresh` and a reboot that starts the old system | set by the refresh mode; `MODE=refresh scripts/test-vm.sh` boots that disk itself |
| `bombadil.smoke=install-update` | install-update | the same as `install` (the checks, then `bombadil-install /dev/vda --yes`), but the next boot's kernel argument is `bombadil.smoke=update` | `06-bombadil-install-update-test.conf` (erases `/dev/vda` without asking) |
| `bombadil.smoke=update` | update, on the installed disk | the common checks, then a restore point, one user unit turned off and `pacman -Syu` of a newer package that the host serves, signed with the image's key (the `update-*` checks); then `bombadil undo` and a reboot, and the old version, the old package and the stub in the home folder are back | set by `install-update`; `MODE=update scripts/test-vm.sh` boots that disk itself ([what `update` does](vm-testing.md#what-update-does)) |
| `bombadil.smoke=undo` | undo, on the installed disk | the common checks, then the brain checks, the layout checks (an encrypted disk's three ways in among them), a restore point filed for pruning, a turn that changes files and the system, `bombadil undo`, `redo` and `undo` again, and a reboot; after the reboot the common checks run again, `undo-applied` checks the system change is gone and `undo-files-stay-after-the-restart` that the files are still as before the turn | set by the install modes; `MODE=installed scripts/test-vm.sh` boots that disk again |
| `bombadil.smoke=install-update` | install-update | the same as `install`, except that the next boot's argument is `bombadil.smoke=update` | `06-bombadil-install-update-test.conf` (erases `/dev/vda` without asking) |
| `bombadil.smoke=install-recover` | install-recover | the live checks without the sign-in, driver and lock ones, then `bombadil-install /dev/vda --yes` with GRUB shown on the serial line; the disk's next boot is `bombadil.smoke=recover` | `07-bombadil-install-recover-test.conf` (erases `/dev/vda` without asking) |
| `bombadil.smoke=recover` | recover, on the installed disk | only the `recover-*` checks: a restore point, `greetd` masked, and three restarts until GRUB goes back ([what `recover` does](vm-testing.md#what-recover-does)) | set by the `install-recover` mode; `MODE=recover scripts/test-vm.sh` boots that disk itself |
| `bombadil.smoke=update` | update, on the installed disk | the common checks, then a restore point, an update of the package from the newer build that the host serves, its checks, `bombadil undo` and a reboot; after the reboot the common checks run again and the old build must be back ([what `update` does](vm-testing.md#what-update-does)) | set by `install-update`; `MODE=update scripts/test-vm.sh` boots that disk itself |

The mail checks, the notification and fake-engine connection checks and the checks of the browser hands do not run in the `undo` and `update` modes, and the
sign-in checks, the driver sets, the volume key and the lock run only in `live`, `install` and `install-update` (and `install-update`,
which is `install`). The `recover` mode runs none of these. The sign-in checks also skip themselves, with a
`SKIP signin` line, on a machine that already has a `~/.config/bombadil/config.toml`, because they pick
other providers and cancel their logins. A fresh ISO has no such file, so `test-vm.sh` treats that line in
the first log as a failure. The name and voice card's checks open that block, right after the question of which AI
to use, and need a guest with no `persona.toml` (see [the traps](vm-testing.md#traps)).

```sh
scripts/test-vm.sh                   # live: checks, then power off
MODE=install scripts/test-vm.sh      # live checks, install to a scratch disk, boot it, test undo
MODE=install-encrypted scripts/test-vm.sh     # the installer with a password: GRUB asks for it once, nothing asks again
MODE=refresh OLD_ISO=old.iso scripts/test-vm.sh   # install with OLD_ISO, refresh with this ISO, put the old system back
MODE=update scripts/test-vm.sh       # install, build a newer package, update to it in the VM, undo the update
MODE=recover scripts/test-vm.sh      # install, break the installed desktop, watch GRUB go back after two failed starts
MODE=update scripts/test-vm.sh       # install, serve a newer signed package to the VM, update it with pacman, undo it
MODE=installed scripts/test-vm.sh    # boot the disk the last install run left (the undo's second boot)
TIMEOUT=2400 scripts/test-vm.sh      # seconds per boot (the default); KVM is used if /dev/kvm is writable
```

`MODE=installed` exits 2 when there is no `out/test/disk.qcow2`, and so does any value of `MODE` that is not one of the six (`unknown MODE=...`). `MODE=update` also needs Docker or Podman, port 8123 on the host and the development key in `out/dev-signing` that signed the ISO ([what `update` does](vm-testing.md#what-update-does)). The install modes need an ISO built with `BOMBADIL_TEST_ENTRIES=1`
(`scripts/build-in-container.sh` passes it on), which keeps the boot entries `02` to `07`; the script exits 2 with the build
line when the ISO lacks the entry a mode needs. They attach the ISO as a USB stick with 8 GB of memory, which is how the
installer meets copy-to-RAM on a real stick. A disk with a
password is asked for it by GRUB on a USB keyboard (OVMF does not see a virtio one): the script types it when
`Enter passphrase` shows on the serial log, and the run fails if the installed system asks a second time. In
`MODE=refresh` the old system is installed from `OLD_ISO` attached as a CD, because its installer takes its kernel from the
stick's own mount, which copy-to-RAM removes; this ISO then refreshes the disk, and the third start is the refreshed system,
which puts the old one back with `bombadil-rollback refresh` and restarts; the script reads only what the start after
that printed, and fails if the old system did not come up or if the refreshed system's own `layout-` and `refresh-`
checks show up in it again. The script boots the newest ISO in
`out/*.iso` (or `ISO`) headless with a serial console, and judges the serial log: it exits 0 only when every log has
`DONE pass=N fail=0`, there is no `FAIL` line and the first log has no `SKIP signin` line (in `MODE=refresh` the logs are
the old install's, the refresh's and the refreshed system's, and the last must end in `REBOOT pass=N fail=0`). `MODE=recover` also needs GRUB's entry `Go back to before` in the installed boot's log and no `REBOOT` line with a failure. Without KVM it uses software emulation with a CPU
that has no AVX (`QEMU_CPU`, default `Nehalem`), because Mesa's JIT crashed on the emulated AVX2. The
display is on VNC `127.0.0.1:99` (`VNC`). Without KVM a picture capture can run out of its time, so the
smoke waits for a calm guest before its picture checks and asks a capture that gave up again with more
time (see [the traps](vm-testing.md#traps)). Logs, screenshots and, in the install modes, a scratch
`disk.qcow2` land in `out/test/`. A failed check's output is in the guest at `/tmp/smoke.<name>.log`, and its last 300
characters are in the `FAIL` line. After each of the first four `FAIL` lines the smoke also prints two `DIAG`
lines, `DIAG <name> windows:` (the class, workspace and pid of every window Hyprland has) and `DIAG <name>
programs:` (the pids of Hyprland, quickshell, foot, footclient, zellij and agentd, and how many chromium
processes run). `tests/test_iso_profile.py` catches a dropped package or bind, a unit
that does not restart, and a change to the smoke's own protocol sooner.

Not run on 2026-11-08: the container has no QEMU and no `/dev/kvm`. `bombadil-smoke` and `test-vm.sh`
pass `bash -n`, `scripts/qmp.py` parses, and the unit tests that read the smoke as text passed
(`tests/test_iso_profile.py`, `tests/test_boot_console.py`). The smoke's checks of connections and notifications
were added after that date and were read and not run; `tests/test_iso_profile.py` reads them as text and passed on
2026-11-09 (46 tests). The modes `install-encrypted` and `refresh`, the layout and refresh checks and the idle check were
added after that and were read and not run on 2026-11-12; `bash -n` passes on `bombadil-smoke`, `bombadil-install`,
`bombadil-rollback`, `bombadil-grub-config` and `scripts/test-vm.sh`, and `tests/test_installer.py` (114 passed and 3
skipped) and `tests/test_iso_profile.py` (51) passed. The `recover` mode was added on 2026-12-25 and was not run in a VM;
`bash -n` passes on `bombadil-smoke` and `scripts/test-vm.sh`. The checks of the browser hands were added on 2026-12-25 and passed
that day on the image under KVM on GitHub's machines, in the `live`, `install`, `install-encrypted` and `update` modes.
`tests/test_smoke_hands.py` runs their lines without a VM, against the real service and a headless Chromium with a
stand-in for `hyprctl`.

## The VM tools

`scripts/vm-tools/` drives an installed VM without a window. The tools assume the layout
`scripts/run-vm.sh` creates: QEMU named `Bombadil`, a QMP socket `out/vm/qmp.sock`, a serial socket
`out/vm/serial.sock` and QEMU's serial log `out/vm/serial.log`. They talk to the guest by QMP (keys,
clicks, screenshots) and by the serial console (a shell). Run them on the host as root, because the
default FIFO is in `/run`, or set `VMFIFO`.

Set `BOMBADIL_TREE` to your checkout first. The tools that find the VM's files (`serialpump`,
`vmlogin`, `vmsh`, `vmpy`, `vmin`, `vmlink`, `vmsmoke`, `vmwatch`, `scratch-up`,
`with-scratch`, `probe` through `vmpy`, and `scripts/wsl-vm.sh`) read it, and its default is the literal
`/root/Bombadil`. `run-vm.sh` puts its sockets in `out/vm` of its own checkout, so from any other path
the tools look in `/root/Bombadil/out/vm` and do not find that VM. `stonecrop` and `lifttrace` are the
exception: they take the socket from their own checkout, or from `QMP`.

| Variable | Default | Meaning |
|---|---|---|
| `BOMBADIL_TREE` | `/root/Bombadil` (the literal path) | where `out/` lives |
| `VMDIR` | `$BOMBADIL_TREE/out/vm` | the VM's files |
| `VMFIFO` | `/run/vmserial.in` | the pipe `serialpump` types from |
| `QMP` | `$VMDIR/qmp.sock` | the QMP socket |
| `T` | 60 | seconds `vmsh` and `vmpy` wait for output |
| `EVERY` | 10 | `vmwatch` only: seconds between screenshots |
| `BASE` | `$BOMBADIL_TREE/out/bombadil.qcow2` | `scratch-up` only: the disk it copies to `out/scratch/scratch.qcow2` on `fresh` or the first run |
| `MEM`, `SMP` | `3G`, `4` | `scratch-up` only: memory and CPUs of the scratch VM (`run-vm.sh` has its own `MEM`, default 6G) |

| Tool | What it does |
|---|---|
| `serialpump` | run once per boot, in the background: keeps the serial log flowing (QEMU's log stalls with no client) and types what the other tools write to the FIFO; it sends XON after every idle second so the guest's output resumes |
| `vmlogin` | logs in on the serial console as `user` with an empty password, whatever prompt it is at; needed again after the guest reboots |
| `vmsh CMD` | types a command and prints what it printed (`RAW=1` types as is) |
| `vmpy < script.py` | runs a Python script in the guest, sent as base64 in 1200-character chunks; arguments are single words |
| `vmin` | `keys meta_l+ret`, `type TEXT`, `click X Y [W H]`, `hover X Y [W H]`, `shot out.png`, over QMP |
| `vmsmoke` | runs `bombadil-smoke` inside the running VM with `BOMBADIL_SMOKE_NO_POWEROFF=1`, pressing the keys and taking the screenshots it asks for; results in `$VMDIR/smoke/` |
| `vmlink up\|down` | sets the network link of netdev `n0`, to see what a person sees offline |
| `vmwatch` | a screenshot every `EVERY` seconds when the screen changed, in `$VMDIR/shots/`; it exits when no QEMU named `Bombadil` is running, which is the usual case with only the scratch VM up (`BombadilScratch` does not match) |
| `probe PROMPT SECS [STOP_AT]` | sends a prompt to agentd's socket in the guest and prints the `status`, `card`, `local`, `turn_start`, `snapshot`, `queued`, `tool`, `text`, `result`, `error` and `turn_end` events, each with its time (other messages, such as `jobs`, `desk`, `setup` and `entries`, and the other event kinds, `plan`, `tool_result`, `file_change` and `unqueued`, are skipped); it ends at `turn_end` or after `SECS`; `_` stands for a space, `@` for `;` and `BANG` for `!` |
| `scratch-up [fresh]`, `with-scratch TOOL` | a headless copy of the disk under `out/scratch/`, and any tool above pointed at it |
| `scratch_api.py PORT LOG` | a scripted Anthropic API for the real `claude` CLI, no model, no quota and no login, bound to all addresses. Keywords, tried in this order after `silent` (accepted and never answered): `ffmpeg`, `password`, `docker`, `vpn`, `tsync`, `volup`, `sysslow`, `sysfile`, `thinkslow`, `slowtool`, `story`, `joke`; `ffmpeg`, `password`, `docker`, `vpn` and `joke` as in `tests/desktop/fake_api.py`. See [the scenarios](#the-scripted-api-scenarios) |
| `stonecrop OUT.png N INTERVAL [X Y W H] [SCALE]` | N frames of the stone in the pill from the VM's own screen, in a row, scaled up: see [Measuring from outside a VM](#measuring-from-outside-a-vm) |
| `lifttrace OUT SECS INTERVAL` | the stone's and the card's top edge about ten times a second, to see whether the pill moves when a card changes size |

`stonecrop` and `lifttrace` are not executable in Git (mode 100644): run them as `python3
scripts/vm-tools/stonecrop ...`. `with-scratch stonecrop` fails the same way; point them at the scratch
VM with `QMP=out/scratch/qmp.sock` instead.

A session on the running VM:

```sh
export BOMBADIL_TREE=$PWD
scripts/run-vm.sh --installed &            # a window; scripts/wsl-vm.sh starts it too
python3 scripts/vm-tools/serialpump &      # once per boot of the VM
scripts/vm-tools/vmlogin
scripts/vm-tools/vmsh 'uname -r'
scripts/vm-tools/vmin shot /tmp/screen.png
```

### Get an installed disk

Every tool above, and the smoke recipe in Extending it, assume an installed disk at
`$BOMBADIL_TREE/out/bombadil.qcow2`. `scripts/wsl-vm.sh` is the one script that produces it without a
window: it builds the ISO, installs it headless onto a 40G qcow2 disk and boots it. Run it as root, on
an Arch host or under WSL (the Windows entry point and the subcommands are in [the Windows
launcher](../architecture/iso-and-install.md#the-windows-launcher)):

```sh
export BOMBADIL_TREE=$PWD
sudo -E scripts/wsl-vm.sh          # the first run builds and installs; later runs boot the disk
sudo -E scripts/wsl-vm.sh reinstall    # wipe the disk (asks first) and install again
```

- It installs `archiso qemu-desktop edk2-ovmf git nodejs npm python` with `pacman -Syu` when one is
  missing and loads the KVM module, so it needs an Arch userland and KVM. It builds the commit the
  checkout is on, so uncommitted changes are not in the ISO. When `BOMBADIL_TREE` is not the checkout, it
  clones the checkout there first.
- The build takes 15 to 30 minutes by the script's own message and is skipped when the git trees of
  `bin`, `src`, `shell`, `share`, `iso`, `install`, `packaging`, `scripts/build-iso.sh`, `scripts/build-package.sh`, `scripts/driver-sets.sh`,
  `scripts/pacman-conf-with-repo.sh` and `scripts/release` match `out/.iso-key` and the development key in `out/dev-signing` is the one the ISO was signed with. The ISO is built with
  `BOMBADIL_TEST_ENTRIES=1`, because the install boots its serial entry. The install
  boots that entry with ` bombadil.smoke` taken off its kernel line, runs `bombadil-install
  /dev/vda --yes` over the serial console with `console=ttyS0,115200` added to the installed system's
  kernel arguments and `BOMBADIL_INSTALL_LEAVE_MOUNTED=1`, so that the new system is still mounted at `/mnt`, pins the
  screen to `RES` (default 1600x900) with a line at the end of the installed `~/.config/hypr/hyprland.lua` (under the stub, among the person's own lines, so it stays through updates and refreshes), unmounts it and
  powers off. It leaves `out/bombadil.qcow2`, `out/.installed` and `out/vm/install.log`.
- The last step opens the VM's window with `run-vm.sh --installed`, which needs a display. The disk is
  complete before that step; no subcommand installs without then booting.
- By hand, the same disk comes from `scripts/build-in-container.sh` or `scripts/build-iso.sh`, then
  `scripts/run-vm.sh --disk` and `bombadil-install /dev/vda` in the guest (see [running it in
  QEMU](../architecture/iso-and-install.md#running-it-in-qemu)). The tools log in through the serial
  console, which an installed system has only when the install added `console=ttyS0,115200` through
  `BOMBADIL_INSTALL_CMDLINE`, as `wsl-vm.sh` and the smoke's install mode do; a disk installed without it
  has no serial login for them.

`wsl-vm.sh update` builds the package from this checkout, signs it with the development key of the disk's image (which
the disk requires), serves it on `127.0.0.1:8123` while the VM runs and boots
the disk; saying "update" to the agent there installs it with pacman, and nothing on the disk is replaced, so the
login, apps and files stay. It is the quick way for a development VM. It refuses a disk installed before Bombadil was
a package: `wsl-vm.sh refresh` stops the VM, takes a `qemu-img` restore point of the disk and runs the installer's own
refresh (`bombadil-install --refresh`, which `MODE=refresh scripts/test-vm.sh` runs) from this checkout's ISO, which
replaces the system and keeps the home folder. Both are tested here only against stand-ins
(`tests/test_vm_harness.py`) and have not yet been run on a real WSL machine; [the VM tools'
README](../../scripts/vm-tools/README.md) says the same.
`run-vm.sh --disk` refuses to attach
a disk that already holds a system to the ISO (larger than 100 MB, unless `FORCE=1`), because the ISO's
boot entries `03` to `06` write `/dev/vda` without asking.

### Rules that the scripts' own comments give

- **Never run a model turn on a copy of a disk that holds a real login.** `scratch-up` warns that
  the copy's CLI refreshes the OAuth token, tokens rotate, and the original can be left with a dead
  refresh token. On a copy use launcher words and `!` commands, or point agentd at `scratch_api.py`
  with `ANTHROPIC_BASE_URL=http://10.0.2.2:18555` and a fake key (the guest reaches the host at
  `10.0.2.2` through QEMU user networking). A phrase the launcher does not know goes to the model:
  `volume up`, `volume down`, `mute` and `unmute` are launcher words that run without one, and `set the
  volume to 65` is not (checked on 2026-11-08 with `launcher.match`, which returns an action for the
  first four and `None` for the last).
- **A copy of a disk that holds a connection holds its tokens.** The connection service keeps them in
  `/var/lib/bombadil-connect/connect.db`, starts at boot as a system unit and starts every connection it finds
  there (`Service.run` in `src/bombadil/connect/service.py`: this is from the code, not from a script's comment
  and was not run), so a scratch copy reaches the same Slack workspace or work tool as the original, with the
  same tokens. Copy a disk that has no connection.
- **`probe` on a real VM runs a real turn**, which spends the account's quota and moves its
  conversation on.
- **`vmsmoke` refuses on a VM that has `~/.config/bombadil/config.toml`**, because the sign-in checks
  restart agentd with stand-ins and pick providers, and `codex login` revokes a stored Codex login.
  `FORCE=1` overrides it, for a scratch copy. The smoke skips its whole sign-in block on a machine
  that has a provider chosen and prints `SKIP signin: a provider is already chosen here, and these checks would change it`
  (`bombadil-smoke`), so a forced run on a copy that has a `config.toml` runs every other check and none
  of the sign-in ones: it does not test sign-in. The refusal stays as a first guard. On a VM with no provider
  chosen, a second run of `vmsmoke` in the same guest fails `no-persona-before-voice`: the name card writes
  `~/.config/bombadil/persona.toml` and nothing in the smoke removes it ([the traps](vm-testing.md#traps)).
- **An update replaces the package's files and restarts only the lid grace**
  (`bombadil-lid-grace.service`). It runs the package's migrate steps, and a running agentd, bar, Mail and
  browser service keep the old code until the next sign-in: sign out and in, or run
  `systemctl --user restart bombadil-agentd bombadil-shell` (the Hyprland start hook restarts the units at every
  sign-in). GRUB's menu is not made again: after a change to the defaults in `/etc/default/grub`, run
  `sudo bombadil-grub-config`, which runs `grub-mkconfig` the way the installer does, in the C locale and with the
  "Loading ..." lines cut, and do not run `grub-mkconfig` itself on a disk with layout 1
  ([Installed OS](../architecture/installed-os.md#what-grub-shows)). The person's own files stay theirs:
  `~/.config/hypr/hyprland.lua` loads Bombadil's part from the package, so a line they or the launcher put under it,
  such as the `Virtual-1` pin, stays, and the smoke's `virtual-display-size` check fails on such a VM
  ([the VM tools' README](../../scripts/vm-tools/README.md); [what an update does to running
  programs](../architecture/installed-os.md#what-an-update-does-to-running-programs)). A disk installed before Bombadil
  was a package has no package to update: use `wsl-vm.sh refresh`.
- **Restart agentd in the guest** with `systemctl --user restart bombadil-agentd`, as `bombadil-setup`
  does. agentd is a user service with `Restart=always` ([the session
  services](../architecture/session-services.md)), so systemd starts it again about a second after a kill
  (`RestartSec=1`).
- **The serial pump's XON stops GRUB's menu countdown** on an install that shows the menu; press
  Enter with `vmin keys ret`. The installer hides the menu, so a normal install boots by itself.
- **A pinned screen passes `virtual-display-size`.** `wsl-vm.sh` appends an `hl.monitor` line for `RES`
  (1600x900 by default) to the person's `~/.config/hypr/hyprland.lua`, under the stub that loads Bombadil's part,
  after the install, and the check fails a `Virtual-` display only when it is narrower than 1280 px,
  so only a pin below that width fails it.
- **Two VMs need memory for both.** `run-vm.sh` defaults to 6G and `scratch-up` to 3G; on a small host
  give the scratch VM less (`MEM=2G scratch-up`). Two runs of `scripts/test-vm.sh` at once need about 14 GB
  ([two runs side by side](vm-testing.md#two-runs-side-by-side)).

Not run on 2026-11-08: the container has no QEMU. The Python tools parse and the shell tools pass `bash -n`.

## Measuring from outside a VM

Some faults exist only on the real screen. The bar's own state can be right while the picture is wrong,
and a test that reads QML cannot see what a compositor does with a window. Two such faults are fixed on
`main`:

- A stone left orange at rest after the bar started. The scene graph dropped a colour change made in
  the first frames, so a face that went from starting to rest 39 ms later kept the starting orange. The
  stone is painted the resting green for its first `settle` milliseconds (400, `share/qml/Bombadil/Stone.qml`),
  and `tests/test_stone_qml.py` keeps that.
- A pill that dipped and swung back for half a second whenever a card changed size, because Hyprland
  animates a layer surface when it resizes. The skeleton `share/hypr/bombadil.lua` turns the `layers` animation off, and
  `tests/test_iso_profile.py` keeps that.

`stonecrop` and `lifttrace` read the VM's screen through QEMU (the QMP `screendump` command), so they
need nothing inside the guest and nothing on the host except Python 3: they parse the PPM themselves
and `stonecrop` writes its PNG with `zlib`. They press nothing and read nothing from a window the VM
does not own. The rest of the folder is in the table under [The VM tools](#the-vm-tools) and in
[`scripts/vm-tools/README.md`](../../scripts/vm-tools/README.md).

What you need:

- A VM with a QMP socket. `scripts/run-vm.sh --installed` makes one at `out/vm/qmp.sock`; `QMP=/path`
  points a tool at another.
- A 1600x900 screen, the default. The coordinates below are for it, with the pill at its 900 px
  maximum width (nothing on the rails and no window sharing the screen); the pill is centred and
  narrows to 360 px beside a window, and the stone moves with it (about 270 px further right).
- For the scenarios, a guest whose agentd talks to the scripted API (below).

### `stonecrop`: the stone at real size, as frames

```sh
python3 scripts/vm-tools/stonecrop out.png 8 0.4                       # 8 frames, 0.4 s apart, at 8x
python3 scripts/vm-tools/stonecrop out.png 12 0.2 358 846 32 32 6      # the 900 px pill's stone, with its glow
```

It takes N screendumps INTERVAL seconds apart, crops each to `X Y W H` (default `628 850 24 24`, the
24 px stone slot of the narrow pill), scales it up without smoothing (`SCALE`, default 8) and writes one
PNG with the frames in a row. The times of the frames are printed, not drawn. The faces have fixed
colours (the tokens in `share/qml/Bombadil/Theme.qml`):

| Face | What the stone shows | Token |
|---|---|---|
| rest, listening | green (95, 179, 107), still (listening leans toward what you type) | `good` |
| working, starting | orange (217, 119, 87), rolling | `accent` |
| needs | amber (224, 169, 59) with a glow: knocking for 9.6 s when the need starts, then still, with one beat of 1.6 s every five minutes | `warn` |
| done | green, one hop with a squash on landing, then still | `good` |
| resting (the AI is out of plan or paused) | the outline whole in grey over a faint fill, still | `muted` |
| offline | the outline alone, broken, red | `bad` |
| stopped | the Stop button's own square, grey | `muted` |

A frame in the wrong colour for the state the pill shows is the fault; a stone that never changes
between frames while the line above says it works is another. A stone that needs you and has been still for ten
seconds is as designed: the knock is a cue and not a loop (see [the idle watch](#the-idle-watch)). To check the stone after the bar starts,
restart the bar in the guest with `systemctl --user restart bombadil-shell` (the command the
Super+Ctrl+Esc bind runs; the bar is a user service with `Restart=always`, so a `pkill -x quickshell`
brings it back within about a second, and a second bar started by hand would clash with it), wait longer
than `settle` (400 ms), and run `stonecrop`. It should be green and still.

### `lifttrace`: does the pill move when a card changes size?

```sh
python3 scripts/vm-tools/lifttrace trace.txt 85 0.1 &
scripts/vm-tools/probe vpn 50            # a card that streams in a box at a time (scripted API only)
wait; cat trace.txt
```

About ten times a second it records the stone's top row and the first grey row at x 352 (the top of the
card, or of the pill when there is none). Each line is `seconds stone_top card_top`, and `None` where
nothing was found. At rest the stone's top is constant (about 853 on 1600x900). Read it for how far and
how long it leaves that value. In the measurement that led to turning the `layers` animation off, the
stone dipped by up to 50 px at every box added, at the final re-layout and when the card went away, and
came back with an overshoot over about half a second; with it off (the skeleton's setting), the same card
left the stone at rest in nearly every sample, except for single samples (0.1 s) at the resize.
`lifttrace` finds the stone by two colours only (green at rest, orange while a turn runs), so an
amber stone is not found, and a wallpaper or a window in those colours at x 368 to 384 confuses it.

### The scripted-API scenarios

`scripts/vm-tools/scratch_api.py` is a scripted Anthropic API for the real `claude` CLI: no model, no
quota, no login. Two of its scenarios make the CLI run a command whose result the pictures should
answer:

| Word in the prompt | What the CLI runs | What should happen |
|---|---|---|
| `tsync` | `sudo systemctl restart systemd-timesyncd` | the turn ends with a card titled `systemd-timesyncd, before and after` whose only difference is the service's "up since" time (`sysmap.receipt` keeps that fact only when nothing else changed); no card if the start time did not change |
| `volup` | `wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.65` | the sound picture reads 65% and the turn ends with a sound receipt, a before and after card; none if the volume was already 65% |

Run it on the host and point agentd in the guest at it:

```sh
python3 scripts/vm-tools/scratch_api.py 18555 requests.log     # on the host
# in the guest: stop the unit's agentd, then start one by hand that talks to it
systemctl --user stop bombadil-agentd
pkill -u user -f 'bin/agentd'
ANTHROPIC_BASE_URL=http://10.0.2.2:18555 ANTHROPIC_API_KEY=sk-ant-fake setsid -f agentd </dev/null >/tmp/agentd.log 2>&1
scripts/vm-tools/probe tsync 25      # on the host: prints every event of the turn with its time
# when done, in the guest, give the socket back to the unit:
pkill -u user -f 'bin/agentd'; systemctl --user start bombadil-agentd
```

The unit has to be stopped first because it has `Restart=always`: systemd would start a killed agentd
again in a second, in the normal environment, and two daemons would then race for the socket. This is
what `restart_agentd` and `agentd_unit_again` in `bombadil-smoke` do.

`tsync` needs systemd-timesyncd in the guest and `volup` a sound output (PipeWire). Both run
`sudo`, which the installed `user` has without a password. Run these on a scratch copy or a VM with
no login that matters (see the rules above); the real `probe` on the real VM is a real turn unless
agentd points at the scripted API.

## The btrfs kernel VM

`tests/vm/btrfs-kernel.sh TEST_DIR [-- extra kernel args]` boots Arch's own `linux` kernel in QEMU on a
btrfs disk laid out the way `bombadil-install` lays it out (`@` on `/`, `@home` on `/home`,
`@snapshots` on `/.snapshots`, and a nested subvolume `@home/user/Projects`), runs `TEST_DIR/run.sh` as
root, prints what it printed and exits with its status. It is for kernel behaviour that a container
cannot give, such as fanotify on a subvolume. There is no systemd in it: the kernel's init is
`tests/vm/btrfs-init.sh`, which mounts what a test needs and the rest of `fstab`, runs `run.sh` with
its output between `BTRFS-VM: BEGIN` and `BTRFS-VM: END rc=N` on the serial console, and powers off.

| Variable | Default | Meaning |
|---|---|---|
| `TIMEOUT` | 900 | seconds before QEMU is killed (exit 124) |
| `REBUILD` | unset | rebuild the cached rootfs and kernel, for a newer kernel |
| `VERBOSE` | unset | stream the whole serial console, not just the test's output |
| `DISK_SIZE` | `8G` | size of the sparse disk image |
| `QEMU_CPU` | `Nehalem` | the emulated CPU when there is no KVM |
| `CONTAINER_RUNTIME`, `BOMBADIL_BUILD_IMAGE`, `BOMBADIL_HOST_NET` | `docker` or `podman`, `archlinux:base`, unset | as for `scripts/build-in-container.sh`; the proxy and `SSL_CERT_FILE` variables are passed on |

The first run builds an Arch root filesystem, kernel and initramfs into `out/btrfs-vm/` with the
network; later runs make a fresh disk image from that cache and boot offline (exit 125 when the VM
stopped before the test finished). It uses KVM when `/dev/kvm` is writable and software emulation
otherwise. Two sample test folders show the shape: `tests/vm/samples/layout/` prints the kernel and
the layout, and `tests/vm/samples/brain-watch/` runs the brain's watcher on that layout. Its
`check.py` has ten numbered checks and prints a `PASS` or `FAIL` line for each: marks on a subvolume
fail with errno 18 as the brain brief expects, the watcher's read-only `subvolid=5` mount in its own
mount namespace works, a rename arrives as one event, a writer is named from its cgroup, throughput,
an offline catch-up and system paths. Start it with `tests/vm/samples/brain-watch/vm.sh`, which stages
`src/bombadil` beside it. Not run on 2026-11-08: the container has no Docker daemon and no QEMU. The scripts pass
`bash -n` and `check.py` parses.

## Map of the repository

| Path | What lives there |
|---|---|
| `bin/` | entry points: `agentd`, `bombadil`, `bombadil-app`, `bombadil-brain`, `bombadil-brain-watch`, `bombadil-browser`, `bombadil-browserd`, `bombadil-connect`, `bombadil-mail`, `bombadil-mail-host`, `bombadil-os-mcp`, `bombadil-boot`, `bombadil-probe`, `bombadil-recovery-key` and `bombadil-signal` (Python; all but the last insert `src/` on the path, and `bombadil-signal` uses the standard library only), `bombadil-check` (bash: one look for a promise or a watcher, run by its unit) and `bombadil-shell` (shell script: Quickshell on `shell/shell.qml` with `share/qml` on the import path, `QT_WAYLAND_FRAME_CALLBACK_TIMEOUT` at 2000 unless it is set). `bombadil-mail` starts the mail service from a checkout, and `bombadil-connect` and `bombadil-browserd` start the connection service and the browser service (on the image they are the commands that the two units run); `bombadil-mail-host` is the program Thunderbird starts for Mail's add-on; `bombadil-probe` is the loop's prober, which looks at Bombadil itself from a unit of its own; `bombadil-signal` is what the coding tools' hooks run |
| `src/bombadil/` | the Python package: `agentd.py` (session daemon), `providers.py`, `signin.py`, `fake_signin.py`, `snapshots.py`, `recovery.py` (the way back after a failed start), `recovery_key.py` and `recovery_card.py` (the disk's recovery key and its card), `procs.py`, `narrate.py`, `launcher.py`, `rest.py` (the AI at rest), `finder.py` (what the pill finds while the AI rests), `notices.py`, `notifications.py` (what the bar's own notification server hands agentd, and the notice that becomes of each), `outbox.py` (a press becomes one act), `proposals.py` (what the agent or the person wants to send and has not yet pressed), `vitals.py` (the Machine widget's numbers), `hardware.py` (what the computer is made of, and which drivers it needs), `awake.py` (what holds sleep off while something works), `jobs.py`, `standing.py` (promises, watchers and routines, kept as systemd user units), `autopilot.py` (their lines, their buttons and the one list of what runs on its own), `routines.py` (what a routine's turn is told, and how it went), `upkeep.py` (the machine's own timers, and holding them), `desk.py`, `away.py` (the Away card's rows and message), `dev.py` (coding sessions: the registry, the states, the launcher's words for them), `voice.py` (agentd's side of the name and voice card, the welcome line and the goodbye), `greet.py` and `greet_sources.py` (the greeting engine and the readers of its facts), `persona.py` (the name and voice file), `tips.py` (the Tips table, its state and its card), `tip_scene.py` (a tip's scene: its vocabulary and the checker for it), `today.py` (the day's card, its line and its facts, made from the calendar copy), `agenda.py` (agentd's side of the day), `calls.py` (which links are video calls, and the window one opens in), `cards.py`, `cardtools.py`, `sysmap.py`, `mcp_server.py`, `hypr.py`, `browser.py`, `ws.py` (a WebSocket client on asyncio streams, and the framing a test server needs), `plaintext.py` (the characters that draw as nothing, named in one place), `apps.py`, `pager.py`, `watch.py`, `remote.py` (`bombadil remote`: a Claude Code session steered from claude.ai/code or the Claude app), `installplan.py` (what `bombadil-install` runs first: the plan checked, and the list of disks), `config.py`, `paths.py`, and `app_runtime.py`, a seven-line shim over `appkit.runtime` kept for callers of the first milestone (nothing in the tree imports it) |
| `src/bombadil/brain/` | the brain: `store.py`, `ingest.py`, `witnesses.py`, `watch.py` (the root watcher), `fanotify.py`, `forks.py`, `service.py`, `client.py`, `focus.py`, `this.py`, `describe.py`, `index.py`, `rules.py`, `actors.py`, `words.py` |
| `src/bombadil/loop/` | the self-improvement loop: `habits.py`, `route.py`, `forms.py`, `offers.py`, `refine.py` (a model asked to split or name one group, off unless turned on), `store.py`, `words.py` and `service.py` (counting and offering, in agentd), `db.py` (`loop.db`, which agentd and the prober share), `ledger.py`, `signals.py`, and `probes.py`, `findings.py`, `runner.py`, `report.py` and `versions.py` (checking, in `bombadil-probe`, and what a report says) |
| `src/bombadil/mail/` | Mail: `service.py` (the user service that owns `mail.sock` and `mail.db`), `engine.py` (Thunderbird as a child of the service), `bridge.py` (the link to the add-on), `store.py`, `protocol.py`, `client.py` (the blocking client of `mail.sock`), `watch.py` (agentd's side), `tools.py` (the seven mail tools), `drafts.py`, `accounts.py`, `text.py`, `fake.py` (the engine that is not Thunderbird). The contract is [docs/MAIL.md](../MAIL.md); the page is [mail.md](../architecture/mail.md) |
| `src/bombadil/connect/` | connections: `service.py` (the system service that owns `connect.sock`, the token store and the message ring), `store.py` (`connect.db`), `protocol.py`, `client.py` (the blocking client of `connect.sock`), `driver.py` (what a driver is), `slack.py` and `slack_setup.py` (the Slack driver, and the walk through making the person's own Slack app), `mcpconn.py` and `recipes.py` (one driver for the five work tools, and what is particular to each as data), `caldriver.py` (a calendar's private link: when to look and what to fetch), `ics.py` (the reader of a calendar file, a process of its own), `calstore.py` (`calendar.db`, the copy) and `calendar_setup.py` (the walk to a calendar's link, and the check for one in what was typed), `manifest.py` (the Slack app Bombadil asks for), `fake.py` (the engine that is not an account), `watch.py` (agentd's side), `tools.py` (the agent's six tools) and `cardmake.py` (the three kinds of card). The contracts are [docs/CONNECT.md](../CONNECT.md) and, for calendars, [docs/CALENDAR.md](../CALENDAR.md); the pages are [connect.md](../architecture/connect.md) and [calendar.md](../architecture/calendar.md) |
| `src/bombadil/browserd/` | the browser service, with two halves behind one socket. Both: `service.py` (who may ask, and the ops), `cdp.py` (one DevTools connection to one tab) and `client.py` (the blocking client and the async one). The half that reads and points, for the Slack setup: `overlay.py` (the scripts it runs in a page, and only those). The hands: `tools.py` (the agent's eight tools, and the broker agentd keeps), `hands.py` (one hand, its acts, and who has the browser), `handtab.py` (one tab with its frames), `handpage.py` (the listener and the drawing in the page), `look.py` (the page as the agent reads it) and `leaving.py` (which buttons are the person's, from `share/bombadil/leaving.toml`) |
| `src/bombadil/appkit/` | the app runtime: `runtime.py`, `check.py`, `placement.py`, `engine.py`, `context.py`, `cli.py`, `tools.py`; `native/` holds the Python types registered into the QML module (`App`, `System`, `Processes`, `Command`, `Vault`, `TextFile`, `Clipboard`, `Agent`, `Highlighter`, and `KitFiles`, the helper behind the kit's `Store`) |
| `shell/` | the Quickshell bar: `shell.qml`, the pill and line (`PillState.qml`, `StatusLine.qml`, `QueueChips.qml`, `SetupChips.qml`, `FoundChips.qml`, `NoticeChips.qml`, `LineButton.qml`, `CardHost.qml`, `AiCard.qml`, `PersonaCard.qml`: the name and voice card, `RecoveryCard.qml`: the card with the disk's recovery key, `PillKeys.qml`: the global shortcuts that give the pill the keyboard, `LevelState.qml`: the volume or the light a key just changed, `Wait.qml`: a timer that goes by the time), what the loop noticed (`LoopState.qml`, `NoticedChip.qml`, `NoticedCard.qml`), coding sessions (`DevState.qml`, `SessionChips.qml`, `SessionPeek.qml`: the dots beside the pill and their peek), the cards that connections make (`MessageFace.qml`, `TaskFace.qml` and `ListFace.qml`, with `Draft.qml`, `DraftBar.qml`, `CardBox.qml`, `CardButton.qml`, `CardScroll.qml` and `ScrollThumb.qml`) and `Notifications.qml`, the bar's own notification server, the desk (`DeskState.qml`, `DeskRails.qml`, `DeskRail.qml`, `DeskStrips.qml`, `DeskStrip.qml`, `DeskCard.qml`, `DeskDrag.qml`, `NowCard.qml`, `RowsCard.qml`, `WidgetsCard.qml`, `TipsCard.qml`, `HyprCover.qml`, `DeskTheme.js`) and `Wallpaper.qml`, the picture on the Background layer under the desk |
| `share/qml/Bombadil/` | the app kit (`import Bombadil`): `Theme.qml`, components, `Style/` (the look of every Qt Quick control), `icons/`, `qmldir`, and two internal components for the shell and the built-in apps that an app the agent writes may not use: `Stone.qml` (the stone) and `TipScene.qml` with `TipScene.js` (a tip's scene) |
| `share/app-template/` | the starter `main.qml` and `app.py` that the `app_template` tool returns |
| `share/apps/brain/` | the Focus window, an app of the kit that the image ships (`main.qml`, `app.py` and its parts) |
| `share/apps/mail/` | the Mail window, another app of the kit that the image ships (`main.qml`, `app.py`, `app.toml` and its parts) |
| `share/apps/tips/` | the Tips window, the third app of the kit that the image ships (`main.qml`, `app.py`, `app.toml` and its parts) |
| `share/apps/noticed/` | the Noticed window, the fourth: what the loop counted, found and changed (`main.qml`, `app.py`, `app.toml` and its parts) |
| `share/mail/extension/` | Mail's Thunderbird add-on (`manifest.json` and the JavaScript modules around `background.js`) |
| `share/connect/` | `recipes/`, one TOML file for each of the five work tools (Notion, Linear, Jira, Todoist and ClickUp), and `client-metadata.json` |
| `share/skills/` | the skills both CLIs load: `bombadil-apps/` (`SKILL.md`, `references/`, `examples/` with `memory` and `password-manager`), `bombadil-mail/` (`SKILL.md`) and `bombadil-connect/` (`SKILL.md`) |
| `share/voice/`, `share/tips/` | `lines.toml`, nearly every word of the greetings, goodbyes and empty places, and `tips.toml`, the Tips rows |
| `share/zellij/` | `config.kdl`, the zellij configuration of a coding session's pane (no bars, no keys of its own), used with `zellij --config` |
| `share/hypr/` | `bombadil.lua`, Bombadil's part of Hyprland's configuration, which the home's `hyprland.lua` loads, and `old/`, the versions shipped before it, by which `homefix.py` tells Bombadil's lines from the person's |
| `share/lock/` | the lock screen and the idle watch: `hyprlock.conf`, `hypridle.conf`, `mark.png` (the mark above the clock) and `screen`, which dims and wakes the screen ([Hardware](../architecture/hardware.md#the-lock)) |
| `share/grub/bombadil/` | the GRUB theme |
| `share/wallpaper/` | `bombadil.png`, the standard wallpaper that `shell/Wallpaper.qml` shows (drawn by `scripts/make-wallpaper.py`), and a README on using a picture of your own; the design is in [boot and the wallpaper](../design/boot-and-wallpaper.md) |
| `iso/` | the archiso profile: `profiledef.sh`, `packages.x86_64`, `pacman.conf` (the build adds the `[bombadil]` repository to a copy of it), `airootfs/` (only what the stick needs and the package does not hold: in `etc/`, the host name, the locale, the pacman mirror list, the mkinitcpio settings and `environment` with `BROWSER`; in `etc/systemd/system/`, the live user's unit `bombadil-live.service`, which also turns on lingering for the user so that the coding sessions outlive the compositor, `bombadil-live-drivers.service`, which runs `usr/lib/bombadil-live/drivers` for a Broadcom Wi-Fi chip, `pacman-init.service` and the serial console's autologin) and `efiboot/loader/entries/` (eight boot entries: `01` and `10`, safe graphics, are in every image; `02` to `07` are for the VM tests and are in an image only when it is built with `BOMBADIL_TEST_ENTRIES=1`) |
| `packaging/bombadil/` | the `bombadil` package ([the installed OS](../architecture/installed-os.md#packages-and-updates)): `PKGBUILD`, `bombadil.install` (the scriptlet that turns the listed units on once) and `root/`, a mirror of `/`: the commands `bombadil-setup`, `-install`, `-rollback`, `-grub-config`, `-key`, `-lock`, `-sleep` and `-smoke` in `usr/bin/`; the units in `usr/lib/systemd/` (user: `bombadil-agentd.service`, `bombadil-shell.service`, `bombadil-brain.service`, `bombadil-mail.service`, `bombadil-browserd.service`, `bombadil-idle.service`, `bombadil-lock.service` and `bombadil-probe.service`; system: `bombadil-connect.service` with its account in `usr/lib/sysusers.d/bombadil-connect.conf`, the brain's root watcher and the smoke; and what logind does at the lid and the power button, in `logind.conf.d/`), the rules for udev (an NVIDIA chip that may turn itself off) and polkit (who may put the computer to sleep) and `usr/share/bombadil/` with `enable.user` and `enable.system` (the units turned on once; Hyprland's start hook restarts agentd and the bar once it has handed them the session's environment, then Mail and the browser service the same way, and starts `foot --server` for the coding sessions' windows; nothing starts a notification daemon, because the bar owns that name), the numbered `migrate/` steps and greetd's config with its wait for the graphics driver; `etc/`: the coding tools' managed settings (`claude-code/managed-settings.d/50-bombadil.json`, `codex/config.toml` and `codex/requirements.toml`: the hooks that run `bombadil-signal`), the browser and Thunderbird policies, `sudoers.d`, `skel/`, GRUB's parts (`grub.d/000_bombadil_screen`: the font and the picture before GRUB's password prompt; `grub.d/11_bombadil_safe_graphics`: the second entry of the menu; `grub.d/12_bombadil_recovery`: the count of starts and the ways back), the way back's units, `bombadil-recovery` initramfs hook and pacman hook, the lock's PAM file and the pacman repository file. `scripts/build-package.sh` adds `bin/`, `src/`, `shell/`, `share/` and `install/` under `/usr/share/bombadil` and links the commands of `bin/` into `/usr/bin` |
| `packaging/bombadil-keyring/` | the `bombadil-keyring` package, which carries the key Bombadil's packages are signed with: `PKGBUILD`, `bombadil-keyring.install`, `signing-key.asc` (the release key's public part), `revoked` (keys that must stop being trusted) and `VERSION` (two lines, `version=YYYYMMDD` and `sha256=` of the key and the revoked list, which a release holds to). [Releases](../architecture/releases.md) says how the key is made and replaced |
| `install/` | `carry.list`, the paths of the live home that `bombadil-install` brings to a new disk; copied into the image with the tree, and read by the installer and its tests |
| `scripts/` | `dev-session.sh`, `build-iso.sh`, `driver-sets.sh` (puts the drivers only some computers need on the image, as package files), `build-package.sh` (builds and signs the two packages), `pacman-conf-with-repo.sh` (the `pacman.conf` that `mkarchiso` reads while the image is built), `build-in-container.sh`, `run-vm.sh`, `test-vm.sh`, `qmp.py` (a small QMP client), `make-wallpaper.py` (draws `share/wallpaper/bombadil.png` from the tokens; needs `pillow`, `numpy` and `cairosvg`), `console-palette.py` (prints the kernel console's colour parameters from the tokens), `wsl-vm.sh` (builds the ISO, installs it headless and boots it; under WSL or on an Arch host) with `bombadil-vm.cmd` (its Windows entry point, see [the Windows launcher](../architecture/iso-and-install.md#the-windows-launcher)), and `vm-tools/`; `release/` is the next row |
| `scripts/release/` | the scripts of the signed repository: `make-signing-key.sh` (run once by the owner), `export-signing-secret.sh` (makes the secret of CI again from the backup of the master key, and puts it on the clipboard without printing it), `dev-key.sh` (the development key of a build that is not a release), `verify-repo.sh` (checks a repository folder the way a computer will), `key-status.sh` (how long the signing key still works), `ci-signing-key.sh` (what both release workflows check about the secret before anything is signed), `fetch-published.sh` (the published packages that `BOMBADIL_REUSE_DIR` is given), `publish.sh` (puts a build in a channel, or moves one to stable) and `channels.py` (what a channel remembers and which build goes to stable) |
| `.github/workflows/` | `packages.yml` (tests every change and builds, signs and publishes every merge to `main` to the testing channel), `promote.yml` (moves a build to stable) and `image.yml` (builds and tests the image in VMs, and publishes it as a release when asked); [Releases](../architecture/releases.md) owns what they do |
| `tests/` | `conftest.py`, `payload.py` (where the package's files are), `fake_sys.py` (made-up laptops as `/sys` trees, for every test that asks what the computer is made of), `qml_theme.py`, `qml_running.py` (what is running in a QML tree: its animations and timers), `mail_stub.py` and `mail_app_lab.py` (stand-ins that the mail tests share), `tip_fixtures.py`, `tip_truth.py` and `tips_app_lab.py` (what the Tips tests share: tips written for the scene renderer, the sentences the real code says, and a stand-in for agentd's socket as the Tips app sees it), `connect_agentd_stub.py`, `connect_fakes/` and `browserd_fakes/` (the stand-ins of connections: the client side of the service's socket, a Slack, a work tracker and a calendar server, and Chromium's debugging port with imitation Slack, Google and Outlook pages; `browserd_fakes/` also starts a real headless Chromium and holds the stage the browser hands work on), `browserd_stub.py` (the service's `hands_*` ops for agentd's tests), `test_*.py`, `fixtures/` (recorded CLI output, in `calendar/` seven calendar files made by hand, and in `loop/` made-up asks and recorded states for the probes), `qml/` (four example windows for `bombadil-app check`, and `quickshell_stub/`, a stand-in for Quickshell's notification module), `mail/` (the JavaScript tests of the add-on, `fake_thunderbird.py` and the lab, see [The tests of Mail](#the-tests-of-mail)), `desktop/` (the Docker test and the idle watch), `standing/` (promises, watchers and routines on a real systemd, run by hand), `vm/` (the btrfs kernel VM and its samples), `repo/` (`run.sh`, `e2e.sh` and `smoke-signing.sh`: real pacman against a signed repository in a throwaway Arch container, see [Releases](../architecture/releases.md)) |
| `docs/` | this documentation (start at [docs/README.md](../README.md)), `docs/tools/check_docs.py` (checks links, anchors, Mermaid diagrams and leaks; see [documenting.md](documenting.md)), and `docs/brand/`, the logos that `tests/test_brand.py` and the README read |
| `pyproject.toml` | package metadata, the extras, the pytest and ruff settings |
| `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `LICENSE` | the front page (`tests/test_brand.py` reads its lockup), [how to contribute](../../CONTRIBUTING.md), the guide for coding agents, and the licence text |
| `.gitattributes` | LF line endings everywhere, CRLF for `*.cmd`, and `*.eml` files left as they are (`-text`) |
| `.claude/settings.json` | a tracked allow-list of commands that Claude Code may run without asking in this repository |
| `out/` | build and test output (ISO, VM disk, logs, `out/btrfs-vm/`); ignored by Git, created by the scripts |

`tests/qml/*.qml` are not run by pytest. Each is a window that loads with `bombadil-app check`, which
reports errors as JSON and saves a screenshot, for example
`bin/bombadil-app check tests/qml/style_gallery.qml --screenshot gallery.png` (add `--wait 2500` for
`charts_gallery.qml`). It needs PySide6, so the four were not run on 2026-11-08. `tests/qml/quickshell_stub/` is not one of them:
`tests/test_connect_cards_qml.py` puts it on the import path so that `shell/Notifications.qml` loads without
Quickshell.

## Conventions

These are visible in the code and the configuration; none is written down elsewhere in the repository.

| Area | Convention |
|---|---|
| Python | 3.11 syntax (`X \| None`, built-in generics), a docstring at the top of every module in `src/bombadil/`, comments that say why. Standard library only outside `appkit/` and the connection service's three real drivers (`connect/slack.py`, `connect/mcpconn.py`, `connect/caldriver.py`) |
| Format and lint | `line-length = 110` is the only ruff setting; ruff's default rules apply. The formatter is not applied, nothing pins the ruff version, there is no type-checker configuration or pre-commit file, and no workflow runs ruff |
| Test files | `tests/test_<surface>.py`; the twenty-five tests of the bar, the pictures it draws, the Tips window and the Mail window end in `_qml` (`test_pill_qml`, `test_stone_qml`, `test_diagram_qml`, `test_desk_qml`, `test_desk_cards_qml`, `test_desk_drag_qml`, `test_found_qml`, `test_notice_qml`, `test_rest_qml`, `test_mail_app_qml`, `test_sessions_qml`, `test_welcome_qml`, `test_persona_card_qml`, `test_recovery_card_qml`, `test_connect_cards_qml`, `test_today_qml`, `test_widgets_card_qml`, `test_pill_keys_qml`, `test_wheel_qml`, `test_level_qml`, `test_tips_card_qml`, `test_tip_scene_qml`, `test_tips_app_qml`, `test_loop_qml` and `test_loop_fixes_bar_qml`), while the eleven other files that load QML or run an app of the kit (`test_appkit_kit`, `test_appkit_native`, `test_appkit_runtime`, `test_appkit_reload`, `test_appkit_agent`, `test_bar_clock`, `test_brain_app`, `test_motion`, `test_tip_truth`, `test_noticed_app`, `test_noticed_with_service`) and the backends of the Mail and Tips windows (`test_mail_app_backend`, `test_tips_app_backend`) have no suffix. There is no `tests/__init__.py`, so test file names must be unique across the folder and modules import each other by bare name (`from test_jobs import Systemd`, `from qml_theme import THEME`, `import test_pill_qml as base`) |
| Test names | a snake-case sentence that states the behaviour (`test_a_dead_session_is_dropped`, `test_the_pill_opens_from_super_and_from_alt_space`); a comment or docstring gives the reason where it is not obvious. A few early tests are short (`test_defaults`) |
| Isolation | the `home` fixture (`tests/conftest.py`) points `HOME`, `BOMBADIL_RUNTIME`, `BOMBADIL_STATE`, `BOMBADIL_CONFIG`, `BOMBADIL_APPS` and `XDG_DATA_HOME` at a temp folder and clears `HYPRLAND_INSTANCE_SIGNATURE`; the brain's and Mail's sockets, databases and folders follow, because `paths` defaults them into the runtime, state and data folders, and so do the coding sessions' registry (`dev/` in the state folder), the Away card's `away.json`, the voice's `persona.toml` (config folder), `said.json` (state folder) and `greeted` marker (runtime folder), and Tips' `tips.json`, and so do the folder `standing/` of the promises, watchers and routines (state folder) and their units (`~/.config/systemd/user` in the temp home, unless `XDG_CONFIG_HOME` is set), the loop's folder `loop/` (state folder) and the words it made (`words.toml`, config folder), and so do the open proposals' `proposals.json` (state folder) and the browser service's `browserd.sock` (runtime folder); the projects folder defaults to `Projects` in the temp home. The connection service's own socket and state folder are the exception: they default to the system's (`/run/bombadil-connect/connect.sock` and `/var/lib/bombadil-connect`), outside the temp home, so a test that talks to the service or to a stand-in for it sets `BOMBADIL_CONNECT_SOCKET` and `BOMBADIL_CONNECT_STATE` itself (the `connect_paths` fixture of `tests/connect_agentd_stub.py` points them into the temp home). An autouse fixture, `no_vitals`, sets `BOMBADIL_VITALS=0` for every test, so agentd does not sample the machine for the Machine card unless a test passes `vitals=`; a second, `no_tips`, sets `BOMBADIL_TIPS=0`, so agentd sends no client the Tips card unless a test passes `tips=`; a third, `no_timers_of_this_machine`, keeps the Autopilot list and "hold everything" from the timers of the machine the tests run on, unless a test passes an `Upkeep` with a stand-in for `systemctl`; and a fourth, `not_this_desktops_bombadil`, clears the sockets and turn variables that a shell started by Bombadil carries (`BOMBADIL_SOCKET`, `BOMBADIL_BRAIN_SOCKET`, `BOMBADIL_MAIL_SOCKET`, `BOMBADIL_BROWSERD_SOCKET`, `BOMBADIL_CONNECT_SOCKET`, `BOMBADIL_TURN`, `BOMBADIL_TURN_SNAPSHOT`, `BOMBADIL_OS`), since a test that starts agentd with `BOMBADIL_SOCKET` set runs against the running agent's socket: it is refused while that agent holds the socket's lock, and where nothing holds it `AgentD.serve` deletes what is there. agentd writes `persona.toml` and the `greeted` marker when sign-in turns ready and no persona is saved, so a test that starts a daemon outside the `home` fixture points `BOMBADIL_CONFIG` and `BOMBADIL_RUNTIME` at a temp folder as well (`_agentd` in `tests/test_appkit_native.py` does), and the sign-in tests of `tests/test_agentd_signin.py` save a persona first, so that the name card does not replace the lines they read. None of them resets `BOMBADIL_PROVIDER`, `BOMBADIL_SHARE`, `BOMBADIL_DATA`, `BOMBADIL_BRAIN_DB`, `BOMBADIL_WATCH_SOCKET`, `BOMBADIL_PROJECTS`, `BOMBADIL_UNITS`, `BOMBADIL_LOOP` or the other `BOMBADIL_MAIL_*`, `BOMBADIL_CONNECT_*`, `BOMBADIL_PROPOSALS` and `BOMBADIL_PRESS_LOG` overrides, so run pytest in a shell that has none of a dev session's other `BOMBADIL_*` variables exported: with `BOMBADIL_PROJECTS` set, 21 of the 26 tests of `tests/test_dev.py` failed on 2026-11-09 (21 of 25 at `ca7f80a`), because they make their projects in `Projects` of the temp home. Use the fixture in any test that touches a path or a socket |
| Fakes | mostly defined in the test module that needs them, not in a shared mock library: `FakeHypr`, `FakeSnaps`, `FakeAgentd`, `FakePanel`, `FakeWatcher`, `FakeVitals`, `FakeBrain`, `FakeZellij`, `Systemd`, `Scripted`. Shared ones are imported from the module that owns them. Mail has three that are shared on purpose: `FakeEngine` and `FakeProcess` in `src/bombadil/mail/fake.py` (the service also runs on them with `BOMBADIL_MAIL_ENGINE=fake`), `StubMail` in `tests/mail_stub.py` (the client side of `mail.sock`) and `Lab` in `tests/mail_app_lab.py` (the service on the fake engine with a fake agentd, for the Mail window's tests). Connections have the same kind: `FakeDriver` in `src/bombadil/connect/fake.py` (the service also runs on it with `BOMBADIL_CONNECT_ENGINE=fake`), `StubConnect` in `tests/connect_agentd_stub.py` (the client side of `connect.sock`, for agentd's tests), `FakeSlack` and `FakeMcp` in `tests/connect_fakes/` (a Slack's Web API and Socket Mode on a local port, and a work tracker's MCP and OAuth servers in one process), with `fake_calendar.py` beside them (calendar files behind links on a local port, reached through the transport that the driver is given), and `FakeChrome` and `FakePage` in `tests/browserd_fakes/` (a stand-in for Chromium's debugging port, with imitation Slack, Google Calendar and Outlook pages that a real Chrome can show as well). The browser hands have two: `StubBrowserd` in `tests/browserd_stub.py` (the service's `hands_*` ops with a state a test can change, for the tests on agentd's side) and `Stage` in `tests/browserd_fakes/hands_stage.py` (the real service, a real headless Chromium with local pages, and a `Person` whose mouse and keys carry no mark). A computer's parts come from `tests/fake_sys.py`, through `BOMBADIL_SYS` or an argument, so no test asks the computer it runs on. Tests give agentd `agentd._NoSnapshots()`, the class `main` also uses when `config.toml` sets `snapshots = false` |
| Async | `@pytest.mark.asyncio` on every `async def test_`, or once for the module as `pytestmark` in `test_mail_bridge.py`, `test_mail_service.py`, `test_mail_e2e_real.py`, `test_connect_mcp.py`, `test_connect_service.py`, `test_connect_slack.py` and `test_ws.py`; agentd is served on a Unix socket in the temp runtime folder and read with `asyncio.open_unix_connection` |
| Recorded data | `tests/fixtures/*.jsonl` are lines a provider CLI printed; `tests/test_sysmap.py` holds recorded command output; a parser is fed text, never the live tool; the brain's watcher tests hold a recorded mount table. The narration tests build their sample passwords at run time (`"not" + "-a-" + "real-one"` in `tests/test_narrate.py`) so no secret scanner mistakes them for real ones, and the connection and browser tests build their Slack-shaped tokens at run time for the same reason; the desktop test's `claude` wrapper uses a literal fake API key |
| Qt tests | `QT_QPA_PLATFORM=offscreen` and `QT_QUICK_BACKEND=software`, which `test_pill_qml`, `test_stone_qml`, `test_diagram_qml`, `test_desk_qml`, `test_desk_cards_qml`, `test_desk_drag_qml`, `test_notice_qml`, `test_sessions_qml`, `test_welcome_qml`, `test_persona_card_qml`, `test_connect_cards_qml`, `test_widgets_card_qml`, `test_pill_keys_qml`, `test_level_qml`, `test_tips_card_qml`, `test_tip_scene_qml`, `test_loop_qml`, `test_motion` and `test_appkit_native` put in `os.environ` (`setdefault`, except the platform in `test_appkit_native`), and which the kit, runtime, reload, `test_mail_app_qml`, `test_tips_app_qml`, `test_noticed_app` and `test_noticed_with_service` tests pass to the processes they start. `test_appkit_agent`, `test_brain_app`, `test_mail_app_backend` and `test_tips_app_backend` set only `QT_QPA_PLATFORM`; `test_found_qml`, `test_rest_qml` and `test_wheel_qml` import `test_pill_qml` and take its settings, and `test_today_qml` and `test_loop_fixes_bar_qml` take those of `test_connect_cards_qml` and `test_loop_qml` the same way. `test_bar_clock` starts a process with Qt's threaded drawing on a null device instead, because it needs the drawing thread that Quickshell has. `tests/conftest.py` puts `share/qml` on `QML2_IMPORT_PATH` for every test, and `test_connect_cards_qml` also adds `tests/qml/quickshell_stub/` to its engine's import path, so that `shell/Notifications.qml` loads without Quickshell. Four forms of skipping without PySide6: `pytest.importorskip("PySide6")` at module level in `test_appkit_agent`, `test_appkit_kit`, `test_appkit_native`, `test_brain_app`, `test_mail_app_backend`, `test_mail_app_qml`, `test_tips_app_backend`, `test_tips_app_qml`, `test_noticed_app` and `test_noticed_with_service`, and inside the tests that need Qt in `test_appkit_runtime` (15 of its 29 tests) and `test_appkit_reload` (19 of its 24), so the rest of those files still runs; `pytest.importorskip("PySide6.QtCore", exc_type=ImportError)` (with the other Qt modules) at module level in `test_pill_qml`, `test_stone_qml`, `test_diagram_qml`, `test_desk_qml`, `test_desk_cards_qml`, `test_desk_drag_qml`, `test_notice_qml`, `test_sessions_qml`, `test_connect_cards_qml`, `test_widgets_card_qml`, `test_pill_keys_qml`, `test_level_qml`, `test_tips_card_qml`, `test_tip_scene_qml`, `test_loop_qml` and `test_motion` (and `PySide6.QtQml` alone in `test_tip_truth`, `PySide6.QtQuick` alone in `test_bar_clock`), which `test_found_qml`, `test_rest_qml`, `test_today_qml`, `test_loop_fixes_bar_qml` and `test_wheel_qml` inherit by importing them; and, in `test_welcome_qml` and `test_persona_card_qml`, a `try` around the import of PySide6 at the top of the file whose error the `app` fixture hands to `pytest.skip`, so the tests that read the QML as text still run; and `test_tips.py` skips inside the tests that draw a card or a scene (95 of its 285, with `pytest.importorskip("PySide6.QtQuick", exc_type=ImportError)`), so the rest of that file still runs. QML warnings and binding errors are collected (`engine.warnings`, `qInstallMessageHandler`) and asserted empty; `BOMBADIL_SCREENS=<dir>` saves a PNG of each state |
| Shell QML | colours come from `Theme` tokens through `import Bombadil as Kit`, and `DeskTheme.js` mirrors them for the desk; every `Text` and `TextField` sets a font family; every launcher runs `bin/bombadil-shell` and none starts `quickshell -p` directly. `tests/test_theme.py` checks exactly this much: `Theme.qml` carries the tokens the shell and the design system name (and that the accent is `#d97757`); in `shell/*.qml`, no hex colour of 6 to 8 digits and no `"white"` or `"black"` (other named colours and 3-digit hex are not checked), a `font.family` or whole `font` in every `Text` and `TextField` block, and `import Bombadil as Kit` as the only import that names the kit; `DeskTheme.js` equal to `Theme.qml` for the tokens it maps; and no `quickshell -p ...shell.qml` in `share/hypr/bombadil.lua`, `scripts/dev-session.sh` and `tests/desktop/driver.py` (another launcher is not checked) |
| Scripts | mostly `bash` with `set -euo pipefail` (`bombadil-smoke`, `vmsmoke` and `vmwatch` use `set -u`, so one failed command does not end the run, `tests/desktop/inside.sh` uses `set -e`, and `tests/vm/btrfs-init.sh`, the VM's PID 1, sets nothing); `bin/bombadil-shell` and `tests/desktop/bin/claude` are `sh`, and `scripts/qmp.py`, `scripts/make-wallpaper.py`, `scripts/console-palette.py` and eight of the VM tools (`serialpump`, `vmsh`, `vmpy`, `vmin`, `vmlink`, `vmlogin`, `stonecrop`, `lifttrace`) are Python. A header comment gives the usage and the variables. Options are mostly variables with defaults; `run-vm.sh` (`--disk`, `--installed`) also takes flags, and `wsl-vm.sh` takes subcommands |
| Smoke lines | `BOMBADIL-SMOKE: PASS <name>`, `FAIL <name>: <tail>`, `SHOT <name>`, `KEYS <bootid>-<n> <qcode>...`, `DONE pass=N fail=M`, and lines for a reader that the host does not act on, except `SKIP signin`: `START`, `REBOOT`, `DIAG`, `NOTE`, `AGENTD-LOG` and `MAIL-LOG`. Each has its meaning and the host's action in [the serial protocol](vm-testing.md#the-serial-protocol) |

The protected files: `tests/test_brand.py` reads `README.md` (it must open with the lockup for dark
and light pages) and checks the sizes of two PNGs in `docs/brand/` and of the GRUB background, and that
the brand SVGs parse, so do not move or rename those files.

## Interfaces other pieces depend on

Variables a developer sets. The paths come from `src/bombadil/paths.py`.

| Variable | Read by | Effect |
|---|---|---|
| `BOMBADIL_PROVIDER` | `agentd.py` (`main`), `cardtools.py` | `fake`, `claude` or `codex`; wins over `config.toml` and counts as chosen |
| `BOMBADIL_RUNTIME` | `paths.runtime_dir` (Python only; `shell.qml` does not read it) | the runtime folder: the agentd socket by default, `brain.sock`, `mail.sock`, `browserd.sock`, `agentd-state.json` and `app-placements.json` with its lock (`hypr.py`); default `$XDG_RUNTIME_DIR/bombadil`, else `/run/user/<uid>/bombadil` |
| `BOMBADIL_SOCKET` | `paths.socket_path`, `shell.qml` | the agentd socket; default `<runtime>/agentd.sock` for Python, and `$XDG_RUNTIME_DIR/bombadil/agentd.sock` for the bar, which reads only this variable. To move a session, set both |
| `BOMBADIL_STATE` | `paths.state_dir` | `turns.jsonl`, `turns/`, `desk.toml`, `jobs/`, `brain.db`, `rest.json`, `mail.db`, `presses.jsonl`, `proposals.json`, `loop/` and more (see Where state lives); default `$XDG_STATE_HOME/bombadil`, else `~/.local/state/bombadil` |
| `BOMBADIL_CONFIG` | `paths.config_dir`, `shell/Wallpaper.qml` | `config.toml`, `words.toml` (the words the loop made), and the optional `wallpaper` file; default `$XDG_CONFIG_HOME/bombadil`, else `~/.config/bombadil`. The bar reads the same folder for `wallpaper`: one path (`~/`, `/` or `file://`) on the last line that is not a `#` comment names a picture, and a picture that fails to load falls back to `share/wallpaper/bombadil.png` (`tests/test_wallpaper.py`) |
| `BOMBADIL_DATA`, `BOMBADIL_APPS` | `paths` | data (default `$XDG_DATA_HOME/bombadil`, else `~/.local/share/bombadil`; it holds `browser/`, the browser's profile, and `mail/`, Thunderbird's profile for Mail) and generated apps (default `~/Apps`) |
| `BOMBADIL_NOTES` | `paths` | the folder `note:` lines are written to (default `~/Notes`) |
| `BOMBADIL_PROJECTS` | `paths.projects_dir` | the folder whose subfolders are the projects that coding sessions start in; default `~/Projects`. A session's own copy of a repository goes in `<it>/.work/<project>/<role>` |
| `BOMBADIL_UNITS` | `paths.user_units` | the folder the units of promises, watchers and routines are written in; default `$XDG_CONFIG_HOME/systemd/user`, else `~/.config/systemd/user` |
| `BOMBADIL_LOOP`, `BOMBADIL_MACHINE` | `paths.loop_dir`, `loop/versions.py` | the loop's folder (default `<state>/loop`), and the person's own word for this kind of machine in a report, such as `laptop VM` |
| `BOMBADIL_BRAIN_SOCKET`, `BOMBADIL_BRAIN_DB` | `paths.brain_socket`, `paths.brain_db` | the brain service's socket (default `<runtime>/brain.sock`) and database (default `<state>/brain.db`) |
| `BOMBADIL_MAIL_SOCKET`, `BOMBADIL_MAIL_DB`, `BOMBADIL_MAIL_FILES`, `BOMBADIL_MAIL_PROFILE`, `BOMBADIL_PRESS_LOG` | `paths.mail_socket`, `mail_db`, `mail_files`, `mail_profile`, `press_log` (and `share/apps/mail/app.py`, for the socket) | Mail's socket (default `<runtime>/mail.sock`), its database (`<state>/mail.db`), the copies of draft attachments and of attachments being fetched (`<state>/mail`), Thunderbird's profile (`<data>/mail`) and the log of presses (`<state>/presses.jsonl`) |
| `BOMBADIL_MAIL_ENGINE`, `BOMBADIL_MAIL_FAKE_DRIP` | `mail/service.py` (`main`) | `fake` runs the service on `FakeEngine`, with sample accounts and no Thunderbird; any other value, or none, starts the real engine. `BOMBADIL_MAIL_FAKE_DRIP=<seconds>` makes the fake engine deliver a canned new mail on that interval |
| `BOMBADIL_MAIL_THUNDERBIRD` | `mail/engine.py` | the Thunderbird executable the engine starts; unset, it uses `thunderbird` on `PATH`. The real-Thunderbird tests read `BOMBADIL_TEST_THUNDERBIRD` instead (see [The tests of Mail](#the-tests-of-mail)) |
| `BOMBADIL_MAIL_SAMPLE` | `share/apps/mail/app.py` | with `BOMBADIL_CHECK=1` (`bombadil-app check mail`), `first-run` or `reply` picks another sample for the window to show |
| `BOMBADIL_CONNECT_ENGINE`, `BOMBADIL_CONNECT_SOCKET`, `BOMBADIL_CONNECT_STATE`, `BOMBADIL_CONNECT_UIDS`, `BOMBADIL_BROWSERD_SOCKET`, `BOMBADIL_PROPOSALS` | `connect/service.py`, `paths.connect_socket`, `connect_state`, `browserd_socket` and `proposals_file`, `scripts/dev-session.sh` | `fake` runs the connection service on `FakeDriver`, with an invented workspace and tracker and no account; any other value, or none, runs the real engine. The service's socket (default `/run/bombadil-connect/connect.sock`), its own state folder (default `/var/lib/bombadil-connect`, which only the service's user can read) and the range `min-max` of user ids it lets in (default 1000 to 59999; a container, or a test run as another user, sets it). `BOMBADIL_BROWSERD_SOCKET` is the browser service's socket (default `<runtime>/browserd.sock`) and `BOMBADIL_PROPOSALS` the file of open proposals (default `<state>/proposals.json`). A dev session sets the first four, into a scratch folder. The other variables of connections (the seconds of the fake sign-in, the OAuth callback port, the client metadata address, Slack's API address, the DevTools port) are in [Connect](../architecture/connect.md) |
| `BOMBADIL_CONNECT_FAKE_CALENDAR` | `connect/service.py` | with `BOMBADIL_CONNECT_ENGINE=fake`, `1` gives the store one connected calendar called Work, once, with a day made up around the moment it is first asked for, so that `today` has something to draw. `scripts/dev-session.sh` does not set it |
| `BOMBADIL_VITALS` | `AgentD.__init__` | `0` turns off the sampling for the Machine card; the autouse fixture `no_vitals` and the desktop test set it |
| `BOMBADIL_TIPS` | `AgentD.__init__` | `0` turns Tips off, so no client is sent the Tips card; the autouse fixture `no_tips` sets it, and `tests/test_agentd_tips.py` hands agentd a `Tips` of its own instead. The desktop test sets it to `0` for every section before the one on Tips, which starts agentd again with it on |
| `BOMBADIL_VOICE_LINES`, `BOMBADIL_GREET_WINDOW`, `BOMBADIL_GREET_DELAY`, `BOMBADIL_IDLE_SECONDS`, `BOMBADIL_UPDATES`, `BOMBADIL_LOCALTIME`, `BOMBADIL_LIVE` | `paths.py`, `voice.py`, `greet.py`, `shell/shell.qml` | the voice's: another table of words, the boot window and delay, the idle timeout, the file of waiting updates, the time zone link, and whether this is the live image. The voice tests set them to move a clock or a file; each is described in [the voice](../architecture/voice.md#interfaces-other-pieces-depend-on) |
| `BOMBADIL_BUDGET_SCALE` | `sysmap._slow` (read at each capture); `providers.MCP_ENV` hands it to Codex's MCP server | a number from 1 to 20 (anything below 1 reads as 1, anything unreadable as 1) that multiplies the time every `system_map` capture is given, for a machine that is slow all the time, such as a guest without KVM. A time a caller asks for (`budget`, as a receipt's snapshot does) is not scaled. `bombadil-smoke` sets it to 1, 4 and 12 on its three tries at a picture. A machine sets it in the environment agentd starts in |
| `BOMBADIL_BAR_INJECT` | `shell/shell.qml` | `1` lets `desk inject` feed the bar a `notice`, `notice_end` or `wheel` message, and `loop chip`, `press` and `notNow` press for the person; no session of the image sets it, and the desktop test does |
| `BOMBADIL_FAKE_PROVIDER` | `providers.Fake.binary` | the program the fake provider runs, default `cat`; read once at import |
| `BOMBADIL_FAKE_SIGNIN`, `BOMBADIL_FAKE_SIGNIN_HOST`, `FAKE_SIGNIN_DELAY`, `BOMBADIL_SIGNIN_TIMEOUT` | `providers.Fake`, `fake_signin.py`, `signin.py` | with `BOMBADIL_FAKE_SIGNIN` set to `auto`, `manual`, `never` or `fail`, the fake provider needs signing in through `fake_signin.py`, which plays a login on localhost (the smoke uses it); `BOMBADIL_FAKE_SIGNIN_HOST=127.0.0.1:9` plays a sign-in server out of reach; `FAKE_SIGNIN_DELAY` is how many seconds its page shows (default 2); `BOMBADIL_SIGNIN_TIMEOUT` is how many seconds a sign-in may wait on its page (default 600) |
| `BOMBADIL_WATCH_SOCKET`, `BOMBADIL_WATCH_STATE`, `BOMBADIL_WATCH_PATH` | `brain/watch.py`, `brain/service.py` (the socket only) | the watcher's socket (default `/run/bombadil-brain/watch.sock`), its state folder (default `/var/lib/bombadil-brain`), and a directory whose filesystem it watches directly for development |
| `BOMBADIL_CHROMIUM_DIRS` | `brain/witnesses.py` | colon-separated Chromium folders the history witness reads instead of the defaults |
| `BOMBADIL_SHARE` | `paths.share_dir` | the installed tree, default `/usr/share/bombadil`, whose `share/` is a subfolder. Code run from a checkout finds `share/` beside `src/` first. The readers differ: `appkit/engine.py` and `appkit/tools.py` append `share/`, `providers.kit_paths` tries `<value>/share` and then `<value>`, and `skill_dir` and `mcp_server.py` also take `<value>` as the `share/` folder itself, which is how `dev-session.sh` sets it, and `connect/recipes.py` tries `<value>/share/connect`, then `<value>/connect`, then the checkout's `share/connect` |
| `BOMBADIL_NO_SCOPE=1` | `procs.py` (`scope_supported`, which `dev.py` asks too) | do not run a turn, or a coding session, in a systemd user scope. It is read once and kept, so a test that sets it also resets `procs._scope_ok` (the `projects` fixture of `tests/test_dev.py` does) |
| `BOMBADIL_REDUCE_MOTION=1` | `shell/shell.qml`, `appkit/engine.py` (`reduced_motion`, `set_reduced_motion`) | sets `Theme.reducedMotion`, the one switch every movement reads: the stone pulses instead of rolling, and the fades, slides and folds of the shell, the desk, the kit and the apps are instant (`Theme.fast`, `normal` and `slow` read 0). See [motion](../MOTION.md) |
| `BOMBADIL_CHECK=1` | set by `bombadil-app check` | tells `app.py` and the programs `Command` runs that it is a check |
| `BOMBADIL_RECOVERY_ROOT`, `BOMBADIL_KEY_ROOT` | `recovery.py` (`bombadil-boot`), `recovery_key.py` (`bombadil-recovery-key`) | a folder read and written in place of `/`, for a test machine |
| `BOMBADIL_RECOVERY_CARD` | `recovery_card.py` | `0` turns the card of the recovery key off |
| `BOMBADIL_ESP` | `bombadil-grub-config` | the mount point that `--if-installed` asks about before it writes the menu, default `/efi` |
| `BOMBADIL_SMOKE_NO_POWEROFF` | `bombadil-smoke` | do not power off or reboot at the end |
| `SHOT_WAIT`, `KEYS_WAIT` | `bombadil-smoke` | seconds (default 8) it waits after asking the host for a screenshot or key presses |
| `BOMBADIL_INSTALL_CMDLINE` | `bombadil-install` | kernel arguments added to the installed system's GRUB |
| `BOMBADIL_INSTALL_GRUB_SERIAL`, `BOMBADIL_INSTALL_LEAVE_MOUNTED` | `bombadil-install` | any value of the first makes the installer send GRUB's output to the serial console too, so that a test host sees the password prompt (the smoke sets it for the encrypted install and for `install-recover`); any value of the second leaves the new system mounted at `/mnt` after a successful install, for a host that adds to it before it shuts down (`scripts/wsl-vm.sh` sets it) |
| `BOMBADIL_GRUB_CFG` | `bombadil-grub-config` | the menu file it writes, default `/efi/grub/grub.cfg`; for a disk installed before layout 1, whose ESP is at `/boot` (see [the VM tools' README](../../scripts/vm-tools/README.md)) |
| `BOMBADIL_TEST_ENTRIES`, `BOMBADIL_COMMIT` | `scripts/build-iso.sh`, passed in by `scripts/build-in-container.sh` | any value of the first keeps the boot entries `02` to `07` in the image (without it a release has only `01` and the safe graphics entry `10`, and a `BOMBADIL_DEV_SERVER` in the shell is ignored); `scripts/wsl-vm.sh` sets it. The second is the short commit that `scripts/build-package.sh` writes, with the date, into `/usr/share/bombadil/VERSION`; the container script reads it outside, where git can read the checkout, and passes `BOMBADIL_PKGREL` (the package's release number) the same way |
| `BOMBADIL_DEV_SERVER` | `scripts/build-package.sh` | any value makes the package's `/etc/pacman.d/bombadil.conf` list the test VM's host (`10.0.2.2:8123`) first, then the channel file (`/etc/pacman.d/bombadil-channel`), then the copy on the disk (`file:///var/lib/bombadil/repo`), so that a VM can update from the host. pacman goes on to a later line only when the one before cannot be reached, and an error answered by the host is not that ([what a computer is told](../architecture/releases.md#what-a-computer-is-told)). `scripts/build-in-container.sh` passes it on for `package` only; `scripts/build-iso.sh` sets it for a build with test entries and unsets it for a release; a release (`BOMBADIL_RELEASE`) refuses it; `scripts/wsl-vm.sh update` and `MODE=update` of `scripts/test-vm.sh` set it for the package they serve |
| `BOMBADIL_RELEASE` | `scripts/build-package.sh`, `scripts/build-iso.sh`, `scripts/build-in-container.sh` | any value makes the build a release: it must be signed with `BOMBADIL_SIGN_KEY`, must have `BOMBADIL_RELEASES_URL` and a `packaging/bombadil-keyring/VERSION` that matches `signing-key.asc` and `revoked`, and refuses `BOMBADIL_DEV_SERVER` and `BOMBADIL_TEST_ENTRIES`. Only the release workflows set it, and `scripts/wsl-vm.sh` unsets it ([Releases](../architecture/releases.md#the-packages)) |
| `BOMBADIL_SIGN_KEY`, `BOMBADIL_GNUPGHOME` | `scripts/build-package.sh`, `scripts/build-iso.sh`, `scripts/build-in-container.sh` | the full fingerprint (40 capital hexadecimal digits) of the key that signs, and the GnuPG home that holds its secret (default `GNUPGHOME`; `scripts/build-in-container.sh` mounts it at `/bombadil-gnupg`). A build that is not a release and has no `BOMBADIL_SIGN_KEY` is signed with the development key |
| `BOMBADIL_RELEASES_URL` | `scripts/build-package.sh`, `scripts/build-iso.sh` (reads the result back), `scripts/build-in-container.sh` | the https address of the folder the releases are downloaded from, with no slash at the end (for example `https://github.com/OWNER/REPO/releases/download`); the build writes `<address>/stable` into `/etc/pacman.d/bombadil-channel`. Without it the file's `Server` line is commented out and the machine takes updates only from the copy on the disk (and the host of a test VM) |
| `BOMBADIL_REUSE_DIR` | `scripts/build-package.sh`, `scripts/build-in-container.sh` | a folder of packages that are already published, each with its `.sig`: one that the build would make again under the same name is taken from there as it is, and a keyring of the same version has to be the tree's. `scripts/release/fetch-published.sh` fills it; the container sees it read-only at `/bombadil-published` |
| `BOMBADIL_PREBUILT_REPO` | `scripts/build-iso.sh`, `scripts/build-in-container.sh` | for a release image: the folder of packages that `scripts/build-in-container.sh package` built and signed in an earlier run (a folder under the checkout's `out/`). The image is built from them in a run that holds no key, and `BOMBADIL_GNUPGHOME` is refused with it |
| `BOMBADIL_KEEP_BUILDS` | `scripts/release/publish.sh` | how many of the newest builds a channel keeps (default 5); testing also keeps the newest build that is old enough to promote |
| `BOMBADIL_KEYRING_ASC`, `BOMBADIL_KEYRING_REVOKED`, `BOMBADIL_KEYRING_PKGVER` | `scripts/build-package.sh` (the first also `scripts/release/publish.sh`) | for a build that is not a release: the public key the keyring holds (default `packaging/bombadil-keyring/signing-key.asc`, used with `BOMBADIL_SIGN_KEY`; without it the development key's), a file of fingerprints for the revoked list (default `packaging/bombadil-keyring/revoked`) and the keyring's version (default the UTC day, `YYYYMMDD`). A release always uses the files and the `VERSION` of the repository. `scripts/wsl-vm.sh` unsets the first |
| `BOMBADIL_DEV_KEY_DIR` | `scripts/build-package.sh`, `scripts/wsl-vm.sh` | where the development key lives (default `out/dev-signing`, made on first use by `scripts/release/dev-key.sh`); `scripts/wsl-vm.sh` sets it to its own folder, and `scripts/build-in-container.sh` refuses it (exit 2), because the container sees only the checkout's `out/dev-signing` |
| `BOMBADIL_E2E_THROWAWAY`, `PORT` | `tests/repo/e2e.sh`, `tests/repo/smoke-signing.sh` (the first); `tests/repo/e2e.sh` (the second) | both scripts install packages into the root of the machine they run on, and refuse to unless it is a container or the first is set to any value; `tests/repo/run.sh` starts a throwaway Arch container (Docker or Podman, with `CONTAINER_RUNTIME`, `BOMBADIL_BUILD_IMAGE`, `BOMBADIL_HOST_NET`, `PACMAN_CACHE` and the proxy variables as in `scripts/build-in-container.sh`) and runs `e2e.sh` in it; `smoke-signing.sh` is run in the same kind of container by hand (its header has the command). `PORT` is where `e2e.sh` serves its repository (default 18123). [Releases](../architecture/releases.md) says what each step proves |
| `BOMBADIL_NO_DRIVERS`, `BOMBADIL_PKG_CACHE` | `scripts/driver-sets.sh`; the first also `verify_drivers` in `scripts/build-iso.sh`, and `scripts/build-in-container.sh` passes it on | any value of the first builds an image without the NVIDIA and Broadcom packages; the second is where the downloaded packages are kept between builds ([the driver sets](../architecture/iso-and-install.md#the-driver-sets)) |
| `BOMBADIL_DRIVERS` | `hardware.py`, which `bombadil-install` asks | the driver sets to add whatever the hardware says: `nvidia`, `broadcom` or both; a value that names neither, such as `none`, adds no set. The smoke's encrypted install sets it |
| `BOMBADIL_SYS` | everything that asks what the computer is made of: `hardware.py`, `awake.py`, `launcher.py`, `tips.py`, `share/hypr/bombadil.lua`, `share/lock/screen`, `bombadil-key`, `bombadil-sleep`, greetd's wait, the NVIDIA power script and the stick's driver step | a folder read in place of `/sys`. The tests set it to a tree of `tests/fake_sys.py`; `BOMBADIL_SYS=<tree> python3 -m bombadil.hardware` prints what Bombadil would say of that computer |
| `BOMBADIL_GRAPHICS_WAIT`, `BOMBADIL_CMDLINE_FILE` | `usr/share/bombadil/greetd/wait-for-graphics`; the second also `bombadil-install` | the most seconds greetd waits for the graphics driver (8), and a file read in place of `/proc/cmdline`; the tests set both |
| `QT_WAYLAND_FRAME_CALLBACK_TIMEOUT` | `bin/bombadil-shell`, `appkit/engine.py` | milliseconds Qt waits for a compositor to answer a frame before it draws the window again; 2000 unless it is set (Qt's own wait is 100). A compositor that draws in software answers a full-screen frame later than that, and the wallpaper then redrew itself without end ([IDLE-COST.md](../IDLE-COST.md)) |
| `IDLE_SETTLE`, `IDLE_WINDOW`, `IDLE_CORE_PERCENT`, `IDLE_COMMITS_PER_SECOND` | `tests/desktop/idle.py` | seconds from starting the bar to the first sample (30), seconds each sample covers (20), the share of one core that the bar, agentd and the brain may use together (10) and the frames a second that the busiest window of the bar may commit (0.25) ([the idle watch](#the-idle-watch)) |
| `IDLE_CPU_LIMIT`, `IDLE_CPU_SECONDS` | `bombadil-smoke` | the share of one core that Hyprland, the bar, agentd and the brain may use together (30), taken as the middle of three slices of that many seconds (10), in the `idle-cpu` check; higher than the desktop test's limit because Hyprland draws in software in the VM |
| `BOMBADIL_SCREENS` | the QML tests | a folder to save a PNG of each state into |
| `BOMBADIL_WATCHER_CMD` | `tests/test_brain_watch.py` | another program the end-to-end test starts instead of `python -m bombadil.brain.watch` |

Set by agentd, not by a developer. agentd adds these to the environment of each turn's process
(`src/bombadil/agentd.py`), and the OS tools and providers depend on them.

| Variable | Set | Read by | Effect |
|---|---|---|---|
| `BOMBADIL_TURN` | for each turn: the turn number | `mcp_server.py` (the `desk` and `job` tools), `mail/tools.py` (the mail tools), `connect/tools.py` (the connection tools) | says which turn the tool speaks for; without a number these tools refuse |
| `BOMBADIL_TURN_SNAPSHOT` | for a turn that took a restore point: its number | `launcher.py` (`_turn_snapshot`) | "undo that" inside a turn skips that restore point and newer ones |
| `BOMBADIL_SOCKET` | for each turn: agentd's own socket path | `paths.socket_path`, so the OS tools reach this agentd | |
| `BROWSER` | for each turn and for a sign-in login: `bin/bombadil-browser` of the checkout when it exists, else `bombadil-browser` | the CLIs | a link the agent opens goes to agentd, which slides the browser panel in |
| `BOMBADIL_SIGNIN` | by `signin.py`, for the login process it runs | `bin/bombadil-browser` | the sign-in's id, sent with the link so agentd knows which sign-in the page belongs to |
| `BOMBADIL_OS=1` | for each turn (`agentd.py`), and for the one-shot command of the brain's descriptions (`brain/describe.py`) | `bin/bombadil-signal` | marks a process as the machine's own agent: the coding tools' managed hooks fire inside its runs too, and `bombadil-signal` does nothing when it sees the mark, except in a session that [remote control](../architecture/coding-sessions.md#sessions-served-by-remote-control) serves. `dev.py` takes it out of a coding session's environment |

A coding session's own processes get four more from `dev.session_env`: `BOMBADIL_SESSION=1`,
`BOMBADIL_DEV_ID` (the session's key, `<project>/<role>`), `BOMBADIL_DEV_RUN` (the id of this run of it) and
`BOMBADIL_PROJECT`. `bin/bombadil-signal` reads the two ids and sends them with every event; `dev.run` reads
the run, and no program in the tree reads `BOMBADIL_SESSION` or `BOMBADIL_PROJECT` (`tests/test_dev.py` pins the
first).

`providers.MCP_ENV` is the list of variable names that `Codex.command` hands to its MCP server
(`-c mcp_servers.bombadil-os.env_vars=...`), because Codex starts MCP servers with a short environment.
An OS tool that reads another variable needs the name added to that list to see it under Codex;
`BOMBADIL_BUDGET_SCALE` is on it, because `system_map` captures inside the os-mcp process
(`test_codex_hands_a_slow_machines_capture_scale_to_the_tool_too` in `tests/test_mcp_server.py`).

What a developer puts in `config.toml` (`src/bombadil/config.py`). `/etc/bombadil/config.toml` is read first and
`$BOMBADIL_CONFIG/config.toml` (default `$XDG_CONFIG_HOME/bombadil/config.toml`, else
`~/.config/bombadil/config.toml`) over it, key by key. The existence of
the user file counts as "the user chose", like `BOMBADIL_PROVIDER`.

| Key | Values | Default | Effect |
|---|---|---|---|
| `provider` | `claude` or `codex` | `claude` | which CLI runs the turns; `BOMBADIL_PROVIDER` wins over it; any other value raises `ValueError` |
| `model` | a model name the CLI accepts | unset | the model for `provider`, as older config files wrote it; passed to the CLI as `--model` unless `[models]` names one for that provider |
| `[models]` | a table: `claude = "..."`, `codex = "..."` | `claude = "sonnet"`, none for `codex` | the model each provider's CLI is asked for. `Config.model_for` takes the table's entry, else a bare `model` for the configured provider, else `DEFAULT_MODELS`, else nothing, and the CLI uses its own default |
| `[effort]` | a table: `claude = "low"` to `"max"` | none | the effort passed as `--effort`; with none, the model's own default |
| `snapshots` | `true` or `false` | `true` | `false` makes agentd use `_NoSnapshots`: no restore point per turn |
| `recovery` | `true` or `false` | `true` | `false` turns off the way back after a failed start ([a start that fails](../architecture/recovery.md)); `recovery.py` reads it, not `config.py` |
| `explain` | `brief`, `normal` or `teach` | `normal` | how much the machine shows without being asked (at `brief` agentd adds no receipts); another value falls back to `normal` |

Choosing a provider in the pill or with `bombadil provider` rewrites the user file with `provider`, a
`model` when one is given, the `explain` it had, the `snapshots` and `recovery` switches and the
`[models]` and `[effort]` tables (`config.save_user`), so any other key a person added does not survive it. The model and effort words, the AI card and `bombadil model` change them
for the next turns of Claude and write them to `config.toml`, changing only those lines (`config.save_choice`); a choice made before there is a file waits in
`$BOMBADIL_RUNTIME/agentd-state.json`.

Script variables are given beside each script above. The commands: `pytest`, `ruff check src tests bin
scripts share iso`, `scripts/dev-session.sh`, `tests/desktop/run.sh`, `scripts/build-iso.sh` (`WORK`,
`OUT`, `BOMBADIL_NO_CLIS`, `BOMBADIL_NO_DRIVERS`, `BOMBADIL_PKG_CACHE`, `BOMBADIL_TEST_ENTRIES`, `BOMBADIL_COMMIT`, and the release variables in the table above), `scripts/build-package.sh REPO_DIR` (the signing and release variables above), `scripts/build-in-container.sh [package]` (`CONTAINER_RUNTIME`,
`BOMBADIL_BUILD_IMAGE`, `PACMAN_CACHE`, `BOMBADIL_HOST_NET`, `BOMBADIL_NO_DRIVERS`, `BOMBADIL_TEST_ENTRIES`, the release variables, and the proxy variables), `tests/repo/run.sh` (real pacman in a throwaway container; the same container variables),
`scripts/run-vm.sh [--disk|--installed]` (`MEM`, `SMP`, `RES`, `GL`, `SSH_PORT`, `FORCE`),
`scripts/wsl-vm.sh [live|update|refresh|reinstall|build|stop]` (`MEM`, `SMP`, `RES`, `GL`, `BOMBADIL_TREE`,
`BOMBADIL_YES`), `scripts/test-vm.sh` (`ISO`, `MODE` as `live`, `install`, `install-encrypted`, `refresh`, `update`, `recover` or `installed`, `OLD_ISO`, `REUSE_DISK`, `TIMEOUT`, `RAM`, `VNC`, `QEMU_CPU`),
`scripts/vm-tools/scratch-up [fresh]` (`BASE`, `MEM`, `SMP`), `tests/vm/btrfs-kernel.sh` (above) and
`scripts/qmp.py SOCK send-keys|screenshot|powerdown`.

## Where state lives

| What | Where |
|---|---|
| a running agentd | the socket `$BOMBADIL_SOCKET` (default `$BOMBADIL_RUNTIME/agentd.sock`); the turn log `$BOMBADIL_STATE/turns.jsonl` and `turns/`; the conversation, and a choice no config file holds yet, in `$BOMBADIL_RUNTIME/agentd-state.json`; a limit or a pause of the AI in `$BOMBADIL_STATE/rest.json`; when the Away card was last seen in `$BOMBADIL_STATE/away.json`; what the voice has said in `$BOMBADIL_STATE/said.json` and whether this login was greeted in `$BOMBADIL_RUNTIME/greeted`; what Tips has taught in `$BOMBADIL_STATE/tips.json`; the open proposals in `$BOMBADIL_STATE/proposals.json`; app slots in `$BOMBADIL_RUNTIME/app-placements.json` |
| coding sessions | the registry `$BOMBADIL_STATE/dev/sessions.json` (written by agentd alone), `$BOMBADIL_STATE/dev/signals.jsonl` (what the hooks said while agentd was away) and the last screen of a session that stopped (`$BOMBADIL_STATE/dev/<slug of the key>.last`), all in `paths.dev_dir`; the projects in `$BOMBADIL_PROJECTS` (default `~/Projects`), with each further session's own copy in `$BOMBADIL_PROJECTS/.work/<project>/<role>`; the sessions themselves are zellij sessions in systemd user scopes, which are not files |
| Mail | the socket `$BOMBADIL_MAIL_SOCKET` (default `$BOMBADIL_RUNTIME/mail.sock`); the database `$BOMBADIL_MAIL_DB` (`$BOMBADIL_STATE/mail.db`); copies of draft attachments in `$BOMBADIL_MAIL_FILES` (`$BOMBADIL_STATE/mail/`); the log of presses `$BOMBADIL_PRESS_LOG` (`$BOMBADIL_STATE/presses.jsonl`); Thunderbird's profile `$BOMBADIL_MAIL_PROFILE` (`$BOMBADIL_DATA/mail`); the logs `mail-engine.log` and `mail-host.log` in `$BOMBADIL_STATE`. A dev session keeps the first four in a scratch folder |
| connections | the connection service's socket `$BOMBADIL_CONNECT_SOCKET` (default `/run/bombadil-connect/connect.sock`) and its databases in `$BOMBADIL_CONNECT_STATE` (default `/var/lib/bombadil-connect`; `connect.db` holds the tokens and `calendar.db` the copy of the calendars, and only the service's user can read the folder); the browser service's socket `$BOMBADIL_BROWSERD_SOCKET` (default `$BOMBADIL_RUNTIME/browserd.sock`). A dev session keeps the first two in a scratch folder. [Connect](../architecture/connect.md) lists the rest |
| the way back and the recovery key | GRUB's variables in `grubenv` on the EFI partition; `/var/lib/bombadil/recovery/` (`armed`, `note.json`); `/run/bombadil-recovery/`; the key in `/var/log/bombadil/recovery-key` until it is saved; `$BOMBADIL_STATE/recovery-seen` ([a start that fails](../architecture/recovery.md#where-state-lives)) |
| the brain | `$BOMBADIL_STATE/brain.db` and `$BOMBADIL_RUNTIME/brain.sock` (the service); `/run/bombadil-brain/watch.sock` and `/var/lib/bombadil-brain` (the root watcher) |
| the loop | `$BOMBADIL_LOOP` (default `$BOMBADIL_STATE/loop/`): the counts and findings in `loop.db`, what agentd and the bar say of themselves, and the reports; the words it made in `$BOMBADIL_CONFIG/words.toml` ([where state lives](../architecture/loop.md#where-state-lives)) |
| promises, watchers and routines | the units in `$BOMBADIL_UNITS` (default `~/.config/systemd/user`) and a folder for each in `$BOMBADIL_STATE/standing/` ([where state lives](../architecture/autopilot.md#where-state-lives)) |
| the user's choice of provider | `$BOMBADIL_CONFIG/config.toml`, over `/etc/bombadil/config.toml` |
| the user's name and voice | `$BOMBADIL_CONFIG/persona.toml`, written when the name card is first asked and when it is answered |
| the user's own wallpaper | `$BOMBADIL_CONFIG/wallpaper`, one path in a file of `#` comments |
| a test's world | a temp folder from the `home` fixture, gone with the test |
| the ISO build | `out/*.iso`; the work folder `WORK` (default `/tmp/bombadil-work`; `wsl-vm.sh` uses `/var/tmp/bombadil-work`) |
| the VM | `out/bombadil.qcow2` (installed disk); `out/.installed` and `out/.iso-key` (what `wsl-vm.sh` built and installed); `out/vm/` (sockets, `serial.log`, `install.log`, `shots/`, `smoke/`); `out/scratch/` (the copy) |
| a smoke run on the host | `out/test/` (`<boot>.serial.log`, `<boot>.qmp.sock`, key markers, screenshots, `disk.qcow2`; the boots are named `live`, `live-install`, `installed`, `old-install`, `refresh` and `refreshed`, by mode; the files are listed in [vm-testing.md](vm-testing.md#running-it)) |
| a smoke run in the guest | `/tmp/smoke.<check>.log` per check, `/tmp/smoke.agentd.log`, `/tmp/smoke.mail.log` with the mail service's scratch folder `/tmp/smoke-mail/`, `/tmp/smoke.notify.log` (the notification check's listener), the connection service's drop-in `/run/systemd/system/bombadil-connect.service.d/` and scratch state folder `/var/lib/bombadil-connect/smoke-fake`, which `connect-unit-restored` takes away, `~/.config/bombadil/persona.toml`, which the voice checks leave behind, and `~/.bombadil-smoke-phase` while an undo run reboots |
| the desktop test | `out/desktop/` (the driver's logs and screenshots, and the idle watch's `idle.log`, `idle-wayland-trace.log` and `idle-<process>.log`) |
| the btrfs kernel VM | `out/btrfs-vm/` (the cached root filesystem, kernel and initramfs, and `runs/<time>-<pid>/serial.log`) |
| the measuring tools | the screendumps `stonecrop` and `lifttrace` ask QEMU to write: `/tmp/stone<N>.ppm` and `/tmp/lt.ppm` |
| a package update in a VM | `out/repo` (the signed repository that `scripts/build-in-container.sh package` or `scripts/wsl-vm.sh update` builds, served on `127.0.0.1:8123` while the VM runs) and the server's log, `out/test/update-server.log` or `out/vm/update-server.log`; in the guest, the pacman.conf `/tmp/update-pacman.conf` |

## Principles it keeps

- [Something true in 200 ms](../principles.md#something-true-in-200-ms): the desktop test fails if
  `turn_start` is later than 200 ms after Enter (`driver.py`), and `tests/test_pill_qml.py` checks that
  "On it" shows before agentd answers. The trap: the scripted API is slow on purpose, so a number
  measured against it is the bar's and agentd's, never a model's. Do not put a model call before the
  first event, and do not loosen a number to quiet a slow run.
- [Records before models](../principles.md#records-before-models): the desktop test counts API
  requests before and after a launcher word, `!uname -sr` and a picture word and expects none. The
  trap: a fixed command that quietly goes through the model; every such command needs a test that
  asserts zero requests.
- [Degrade and recover](../principles.md#degrade-and-recover): the suite runs with parts missing, on
  purpose: no snapper (`_NoSnapshots`), no Hyprland (`home` clears the signature), no PySide6 (the QML
  modules skip), no root or no btrfs (the watcher tests skip or read recorded tables), no Thunderbird
  (the mail tests run on `FakeEngine`, and the ones that need a real Thunderbird skip), no Slack or work tool (the
  connection tests run on `FakeDriver`, `FakeSlack` and `FakeMcp`), no Chrome (the browser service's tests run on
  `FakeChrome`, and the ones that need a real one skip), no network
  (`BOMBADIL_FAKE_SIGNIN_HOST`, the smoke's `signin-offline`). The trap: another dependency with no test
  for the day it is missing.
- [One design language](../principles.md#one-design-language): `tests/test_theme.py` fails on a 6 to 8 digit hex
  colour or a `"white"` or `"black"` string literal in `shell/*.qml`, a `Text` without a font family, or a `DeskTheme.js`
  value that differs from `Theme.qml`. The trap: a quick hex colour in a shell file; add the token to `Theme.qml` instead.
- [Quiet at rest, and every movement means one thing](../principles.md#quiet-at-rest): the stone rests
  green and still and the pill does not move when a card changes size. `tests/test_stone_qml.py` keeps
  the first 400 ms resting green, `tests/test_iso_profile.py` keeps Hyprland's layer animation off, and
  `stonecrop` and `lifttrace` show what the screen does. `tests/desktop/idle.py` and the smoke's `idle-cpu` hold the stack to a share of a core and the bar to a rate of frames while nothing happens, and `tests/test_stone_qml.py` keeps the stone's knock a cue that ends. `tests/test_motion.py` keeps the still version of
  every movement under `BOMBADIL_REDUCE_MOTION=1`, and its guard fails on a QML animation that does not read
  `Theme.reducedMotion`. The trap: a motion that no QML test can see because the compositor adds it (the
  compositor's own window and drawer slides do not read the switch); measure it on a VM.
- [Nothing runs unseen](../principles.md#nothing-runs-unseen): the desktop test asserts that no
  `sleep 120` survives Stop, root one included, and the smoke asserts that Super+Esc ends a `!` turn.
  The trap: a background process that Stop cannot reach; add a check that it is gone after Stop.
- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): the mail tools
  give the agent no way to send (`test_the_five_mail_tools_are_there_and_none_of_them_sends` in
  `tests/test_mail_tools.py`) and the eight connection tools likewise
  (`test_the_connection_tools_are_listed_and_none_of_them_sends` in `tests/test_mcp_server.py`), and
  `tests/test_outbox.py` checks that a press, of a mail or of a proposal, does one act, once, and that a
  press from inside an agent's turn is refused. The trap: a tool or message added later that sends on the agent's
  word; any act that leaves the machine needs a test that the agent cannot cause it.
- [Full access with undo](../principles.md#full-access-with-undo): only the smoke's `undo` mode proves that
  undo survives a reboot. The trap: treating the unit tests, which use a fake snapshot object, as proof
  of a change to the installer or `bombadil-rollback`; run `MODE=install scripts/test-vm.sh`, `MODE=refresh` for the installer's refresh and `bombadil-rollback refresh`, and `MODE=recover` for the boot menu, the initramfs swap and `bombadil-boot`.

## Extending it

### Add a unit test

1. Pick the file from the table above and copy the nearest test. Add no module unless the surface is
   one of its own.
2. Take the `home` fixture for anything that touches a path or a socket (`tests/conftest.py`). It does not
   reset every `BOMBADIL_*` variable: see Isolation under Conventions. Write it to pass for any account on any
   machine: GitHub's `suite` job runs as an ordinary user rather than root, with its own time zone and newer
   Python and Node. Take a uid from `os.getuid()`, give a stand-in for a tool that answers from the machine it
   runs on (`timedatectl`), and open a file that a tool wrote closed (`chmod`) before reading it. In code, do not
   only `wait()` for a child process that may have more to say: in Python 3.14, as before 3.12, that wait can last
   until its output has been read to the end (`CalendarDriver._read` reads it, `_exited` in `agentd.py` looks at the
   exit code).
3. For agentd, mark the test `@pytest.mark.asyncio`, build `agentd.AgentD(providers.Fake("x"),
   agentd._NoSnapshots())`, serve it with `_start(d)`, send with `_ask(w, "text")` and read with
   `_read_until(r, "turn_end")`; end with `w.close()` and `server.cancel()`. `_start` reads the four
   greeting messages (status, entries, setup and the coding sessions' `dev` message) for you; a notice that has not
   ended, a message, task or list card that is still open and a proposal that was mid-press at a restart come
   before the `dev` message (a test of those reads up to it), and the Away card, when it is up, after it. The autouse `no_machine_captures` fixture in
   `tests/test_agentd.py` stubs the machine pictures. To script what a CLI prints, use `Scripted` (defined
   in `tests/test_agentd.py`) with a Python one-liner that prints stream-json lines. Two traps. These
   helpers are `tests/test_agentd.py`'s, where `_start` returns `(server, r, w)`; `tests/test_agentd_signin.py`
   has its own `_start(d)` that reads only the first three greeting messages and returns `(server, r, w, setup)`,
   and `_send` and `_until` instead of `_ask` and `_read_until`. And `providers.Fake` runs `cat` through `Fake.binary`, which is read from
   `BOMBADIL_FAKE_PROVIDER` once, at import: a test that needs another program sets `providers.Fake.binary`
   (for example with `monkeypatch.setattr`), because setting the variable then has no effect.
   `tests/test_agentd_rest.py`, `tests/test_agentd_found.py`, `tests/test_agentd_away.py`,
   `tests/test_agentd_desk_keep.py`, `tests/test_agentd_connect.py` and `tests/test_mail_agentd.py` import their helpers from `tests/test_agentd.py`
   (the mail one adds `StubMail` from `tests/mail_stub.py`, the connection one `StubConnect` and the
   `connect_paths` fixture from `tests/connect_agentd_stub.py`).
4. For an os-mcp tool, find where it is registered, because there are five places
   (`src/bombadil/mcp_server.py`). `@t(name, description, properties, required)` inside `OsTools._register`
   defines most of them. At its end it calls `cardtools.register(self)` (`show_card` and `system_map`),
   `mail_tools.register(self)` (`bombadil.mail.tools`: the seven mail tools, whose own steps are in
   [Mail](../architecture/mail.md#extending-it)), `connect_tools.register(self)` (`bombadil.connect.tools`: the six
   connection tools, described in [Connect](../architecture/connect.md)) and `app_tools.register(self)`
   (`bombadil.appkit.tools`),
   whose app tools replace the `create_app`, `open_app`, `list_apps` and `app_template` that `_register`
   defined earlier. Register a tool before the `app_tools.register` call: `test_app_tools_are_listed_together_and_point_at_the_guide` (`tests/test_appkit_tools.py`) expects
   the last ten tools to be the app tools. The model learns of a tool from its description in
   `tools/list`, from `providers.system_prompt()` for the few it names, and for app tools from
   `share/skills/bombadil-apps/SKILL.md`; edit the last two only when the tool changes how the agent
   should behave. Add the tool's line to `_os_tool` in `src/bombadil/narrate.py` and a row to the
   `test_tools_in_plain_words` table in `tests/test_narrate.py` (rows are `(name, args, text, done)`, and
   the name is `mcp__bombadil-os__<tool>`; the `(command, text, risk)` table is for shell commands)
   before the test below: `tool_step` falls back to "Working on it" for an unknown `bombadil-os` tool,
   which tells the person nothing (see [Nothing runs unseen](../principles.md#nothing-runs-unseen)).
   `tools/list` returns all of them, so a test can also check a schema. The helpers go with the file:
   `tests/test_mcp_server.py` builds `mcp_server.OsTools(FakeHypr(), FakeSnaps())` (both stand-ins are
   defined in that file) and calls `call(server, "tool_name", arg=...)`; `tests/test_appkit_tools.py` has
   its own `FakeHypr`, `make()` and `call(server, tool, **args)`; `tests/test_cardtools.py` uses the
   `tools` fixture and `call(tools, "tool_name", {...})`, which takes the arguments as a dictionary. A
   test in another file needs its own copy of the stand-ins or an import from the module that defines
   them.
5. For a provider adapter, save the lines the CLI printed as `tests/fixtures/<provider>-<case>.jsonl` and
   assert on `[e for line in lines for e in provider.parse(line)]`. `parse` must read a line of the wrong
   shape as nothing and not raise (`ODD_LINES` in `tests/test_providers.py` feeds both adapters such lines),
   and agentd skips a line the parser still cannot read (`_safely` in `src/bombadil/agentd.py`, pinned by
   `test_a_line_the_parser_chokes_on_is_skipped_and_the_answer_still_arrives`). A provider is a subclass of
   `Provider` in `src/bombadil/providers.py` that sets `name`, `title` and `binary` and defines `command`
   and `parse`. `command` must hand the CLI the `bombadil-os` MCP server (`providers.mcp_config`, or
   Codex's `-c mcp_servers.bombadil-os.*` overrides with `providers.MCP_ENV`) and `providers.system_prompt()`,
   or the agent has no OS tools. `describe_command(model=None)` is the one-shot command the brain uses for
   its one-line descriptions (the prompt on standard input, the answer on standard output, no tools, no
   MCP servers, nothing saved); the base class raises `NotImplementedError`, so a provider without it
   gets no descriptions, and `tests/test_brain_describe.py` pins the two that exist. For signing in,
   `Claude` and `Codex` override `login_command` (the base `signin_command` returns it; only `Fake`
   overrides `signin_command`), `signin_url_kind` and `signed_in`; `code_from_url` is overridden by `Claude`
   and `Fake` only, because Codex's sign-in page returns to the CLI by itself and has no code to paste. Between
   them the two also set or override `signin_host`, `credentials`, `SIGNED_OUT`, `SIGNIN_ERRORS`,
   `ends_when_signed_out`, `login_replaces`, `quiet_factor`, `is_progress` and `env()` as the CLI needs (the comments in `Provider` say what each is for). It is registered in four places:
   `providers.PROVIDERS`; `config.PROVIDERS`, which `config.toml`, the first-run picker and `bombadil provider` and `bombadil signin`
   accept; `launcher.PROVIDER_WORDS`, the words that follow a verb such as "use" or "switch to"; and
   `sysmap.PROVIDER_HOSTS`, the host the network picture probes. `providers.PROVIDERS` alone makes the name
   reachable only through `BOMBADIL_PROVIDER`, which is how `fake` is registered, and `fake` shows how a
   stand-in is made. The ISO knows only `claude` and `codex` by name: `bombadil-setup` (`select provider in
   claude codex`, the `npm install` and login lines), `scripts/build-iso.sh` (which installs the two CLIs),
   the usage text in `bin/bombadil` (`claude|codex`), `bombadil-install` (which copies `.claude`,
   `.claude.json` and `.codex`) and the smoke's `claude-cli` and `codex-cli` checks. A provider for the
   installed system needs each of them.
6. Run `pytest -q -x -k <your test name>`, then the whole file.

### Add a QML test

For a shell component that does not import `Quickshell`:

1. Copy the head of `tests/test_pill_qml.py`: `os.environ.setdefault` for `QT_QPA_PLATFORM` and
   `QT_QUICK_BACKEND`, the `pytest.importorskip("PySide6.QtCore", exc_type=ImportError)` lines, and a
   module-scoped `app` fixture that returns the `QGuiApplication`.
2. Write a `HARNESS` string: a `Window` that imports the `shell/` folder by URL and instantiates the
   component beside a real `PillState` or `DeskState`, with signals recorded into a property.
3. Write a helper class that loads it with `QQmlApplicationEngine`, collects `engine.warnings` and Qt
   messages into a list, and pumps events with `processEvents`. Expose `send(**event)` (the same
   dictionary agentd would send, through `QMetaObject.invokeMethod(pill, "handle", ...)`), `item(objectName)`
   and `click`.
4. Give every item you assert on an `objectName` in the QML. Assert on properties, visibility, text and
   `grabWindow()` pixels, and finish with `assert helper.warnings == []`.
5. Add `snap(name)` that saves a PNG when `BOMBADIL_SCREENS` is set.
6. For a component that must be still at rest, ask the tree what runs: `running_things(root)` in `tests/qml_running.py`
   lists the running animations and timers under an item, a window or any `QObject`, behaviors included, and an empty
   list means nothing in it can change.

For a kit component, add a test to `tests/test_appkit_kit.py` with `run(home, qml, body)`: the snippet becomes
`root` in a child process with its own offscreen engine, `body` is Python run there (`spin`, `wait_until`,
`click`, `swipe` and `hexa` are predefined), and whatever it puts in `out` comes back as a dict to assert on.
A native type goes in `tests/test_appkit_native.py` through the shared `kit` fixture and `make(kit, source)`.
Then add the component to a gallery in `tests/qml/` and run `bin/bombadil-app check <gallery> --screenshot
out.png`.

A shell file that imports a Quickshell module can still be loaded offscreen when the module is stood in for:
`tests/test_connect_cards_qml.py` adds `tests/qml/quickshell_stub/` to the engine's import path
(`engine.addImportPath`) and loads `shell/Notifications.qml` over a `NotificationServer` that has the same
properties and an `arrive` method that hands the shell a notification as the real one would.

### Add a desktop-test scenario

1. If the scenario needs the model to act, add a branch to `do_POST` in `tests/desktop/fake_api.py`:
   `elif "<keyword>" in first:`. Use `text(...)`, `thinking(...)` and `tool(id, name, input)`; set
   `stop = "tool_use"` after a tool call and branch on `after_tool` (or `rounds`) for the next request.
   Put the branch where no earlier keyword matches the prompt.
2. In `tests/desktop/driver.py`, mark the event list (`n = mark()`), summon the pill (`summon()`), type
   (`typ("...")`), press Enter (`key("Return")`), then wait for an event with `wait(ev("kind", field=value),
   timeout, n)`.
3. Record the result with `check("what must be true", ok, detail)` and take a picture with `shot("NN-name")`.
   Use `send({...})` for a raw agentd message, `desk_ipc(...)` and `inject(...)` for the shell, and
   `api_requests()` to assert that no model call happened. `desk_ipc` and `desk_state` are defined just
   before the desk section of the driver (the one commented `# 8.`) and `inject` at the start of the next
   (`# 9.`), so a check placed earlier in the file cannot call them. The section numbers in the comments
   do not follow the file's order, so go by where a helper is defined. The connections section (`# 31.`) defines `click`, `say_to_connect` (one
   request to the service's socket) and `notify` (a notification on the session bus) where it starts. To read a pixel of a picture use `mean_pixel(name, x, y)`
   (the mean of a small square, for a dithered picture) or `pixel(name, x, y)`.
4. Put the checks before the "the shell logged no QML errors" check, which reads the whole Quickshell log.
   The connections section and the wallpaper section after it each start a shell again, with a log of their own
   (`quickshell-connect.log` and `quickshell-wallpaper.log`), so a check that needs the first shell comes before
   that check. The section on Tips reads `quickshell-wallpaper.log` for its QML errors, and every section before it
   runs with `BOMBADIL_TIPS=0` (the Tips section starts agentd again with it on, and the loop's, the last, runs after it). A feature with a state that can last (a
   long job, a waiting question) also gets a quiet scene in `tests/desktop/idle.py` ([the idle watch](#the-idle-watch)). Run
   `tests/desktop/run.sh` and read `out/desktop/driver.log` (and `idle.log`); a failing check prints `FAIL` with its detail.

### Add a smoke check

1. Open `packaging/bombadil/root/usr/bin/bombadil-smoke` and put the line in the block that matches the mode.
   A check that runs in every mode goes in the first part of the file, before any block that tests
   `$mode`, with the coding-sessions block (a shell session on `~/Projects/smoke`, which needs no provider
   login) and the mail unit checks (the `undo` mode runs these before and after the reboot); the checks of the
   connection and browser services also run in every mode, and sit after the mail block. Then come these
   blocks, in this order: `if [[ -z "$round_trip" ]]`, the mail checks on the fake engine, which every mode
   but `undo` and `update` runs; a second `if [[ -z "$round_trip" ]]`, the notification checks, the connection service on
   its fake engine and, last in it, the browser hands; `if [[ "$mode" =~ ^(install|live|)$ && ! -e "$signin_config" ]]`, the sign-in checks, which run only
   in those modes and on a machine with no provider chosen (when there is one the smoke prints `SKIP signin` instead);
   the idle check (`idle-cpu`), which runs in every mode after a wait for a calm guest, and after it the loop's checks
   (`loop-*`), the `package-*` and the `laptop-*` checks, in every mode too; `if [[ "$mode" =~ ^(install|live|)$ ]]`, the driver sets, a volume key and the lock,
   which need the stick and its account without a password; then one block for each mode that installs or refreshes:
   `if [[ "$mode" == "install" ]]`, `"install-encrypted"` and `"refresh"`, each the installer's own check; `if [[ "$mode" == "undo" ]]`, before the reboot, for the brain checks, the layout checks, the restore-point
   checks and the reboot test (a brain check needs a btrfs root, which only the installed system has);
   `if [[ "$mode" == "update" ]]`, for the package's update and its undo; and
   `if [[ "$mode" == "update" ]]`, for the update and its undo; and `if [[ "$mode" == "refreshed" ]]`, for the layout and refresh checks and the undo of the refresh.
2. A check is `check NAME command args...`. It passes when the command exits 0, and its output goes to
   `/tmp/smoke.NAME.log`, so `NAME` must be unique. Poll with `wait_for SECONDS command args...`. `calm`
   is true when the guest's one-minute load average is under 1.5: `wait_for 240 calm` before a step that
   a busy guest makes slow, as the smoke does before its pictures and its key presses. It is defined once,
   ahead of the first of them, and `tests/test_iso_profile.py` keeps it so.
3. Use the helpers: `as_user` runs a command in the user's session; `mcp_call TOOL 'JSON'` calls an os-mcp tool;
   `hypr_json WHAT` is `hyprctl -j` retried; `has_client 'python expression on c'`, `special_shown NAME`,
   `active_is CLASS` and `drawer_gone` read Hyprland; `agentd_send 'JSON'` writes to the agentd socket;
   `connect_says OP EXPRESSION` asks the connection service as the person's own process and tests its answer `r`
   against the expression; `notice_from_agentd SOURCE [TEXT]` and `notice_on_the_line SOURCE` look for a notice
   of that source on agentd's socket and on the line; `fake_connect` and `restore_connect` put the service on its
   fake engine through a drop-in, and back, for a check that needs a connection.
4. If a person would press keys or look at the result, ask the host: `keys meta_l+esc` (qcodes, `+` for a chord)
   and `shot NAME`. `test-vm.sh` and `vmsmoke` both answer these lines.
5. If the check needs a package or a file, put it in the image: a package in `iso/packages.x86_64`, a file of
   Bombadil's own under `packaging/bombadil/root/` (it comes in with the `bombadil` package, which sets the modes
   of its files), and a file only the stick needs under `iso/airootfs/` (an executable there needs a line in
   `file_permissions` in `iso/profiledef.sh`, or a unit that starts it with `bash`, as `bombadil-live-drivers.service`
   does).
6. Try it on a running VM without building the ISO again. `bombadil-smoke` is a file of the package, so a changed
   script reaches an installed VM as an update. It needs an installed disk (see [Get an installed
   disk](#get-an-installed-disk)), `BOMBADIL_TREE` set to your checkout and KVM, and the change committed:
   `scripts/wsl-vm.sh` takes the checkout's last commit. With the VM stopped, `scripts/wsl-vm.sh update` builds the
   package, serves it to the VM and boots the disk; say "update" to the agent there, then run the new script from
   the host:

   ```sh
   export BOMBADIL_TREE=$PWD
   python3 scripts/vm-tools/serialpump &             # once per boot of the VM
   scripts/vm-tools/vmlogin
   scripts/vm-tools/vmsmoke                          # FORCE=1 on a scratch copy that has a config.toml
   ```

   `vmsmoke` refuses on a VM that has a provider chosen (`~/.config/bombadil/config.toml`), so a scratch copy of the
   disk from `scratch-up` is the usual place for it (`scripts/vm-tools/with-scratch vmlogin`, then
   `FORCE=1 scripts/vm-tools/with-scratch vmsmoke`). The final proof is `scripts/test-vm.sh`: `MODE=update` runs the
   install, a newer package, the update and an undo (`REUSE_DISK=1` on the disk the last run left), `MODE=install`
   if you changed the install or undo blocks, `MODE=install-encrypted` for the encrypted install and
   `MODE=refresh OLD_ISO=old.iso` for the refresh blocks and `MODE=recover` for the `recover-*` ones.

### Add a tip

The change that adds something a person can ask ships the tip that teaches it, in the same pull request ([how a tip is
added](../TIPS.md#how-a-tip-is-added) has the steps). In short: a `[[tip]]` row in `share/tips/tips.toml` with every
gate it needs in `needs` (a gate is a fact that `read_facts` sets, so a branch without the code hides the tip), and its
scene in `beats`. Then run the three files that hold it:

```sh
QT_QPA_PLATFORM=offscreen pytest tests/test_tips.py tests/test_tip_truth.py tests/test_agentd_tips.py -q -rs
```

`tests/test_tips.py` and `tests/test_agentd_tips.py` need no PySide6, but 95 of the 288 tests of the first (on 2026-11-12) draw a card or
a scene and skip without PySide6's QtQuick (one more skips without the Inter font), and the whole of
`tests/test_tip_truth.py`, which holds every sentence a scene shows to the code that says it, skips without PySide6. A
run on a machine without it therefore passes while it checks less: install PySide6 (the `apps` extra) and the Inter
font for the whole check, and read the skips that `-rs` lists. `BOMBADIL_SCREENS=<dir>` saves the contact sheets of the
posters and the frames of each scene, to look at.

### Add a kernel-level test

Put a `run.sh` in a folder, run `tests/vm/btrfs-kernel.sh <folder>`, and read the `BTRFS-VM` lines. The
folder is copied to `/test` in the guest and `run.sh` runs there as root with `/test` as its directory;
copy `tests/vm/samples/brain-watch/vm.sh` when the test also needs the repository's `src/bombadil`.
Exit non-zero for a failure; the harness returns that status.

## Tests

The tests that guard this page's subject, the development setup itself:

| File | Guards |
|---|---|
| `tests/test_theme.py` | `Theme.qml` carries the tokens the shell and the design system name, and `DeskTheme.js` equals it; `share/hypr/bombadil.lua`, `scripts/dev-session.sh` and `tests/desktop/driver.py` never start `quickshell -p` bare; `bin/bombadil-shell` puts `share/qml` on the import path; the package links `bombadil-shell` into `/usr/bin` and the bar's unit runs it from there; `shell/*.qml` has no 6 to 8 digit hex colour, `"white"` or `"black"`, and every `Text` sets a font family |
| `tests/test_brand.py` | the README banner, the installed icons, the sizes of two PNGs in `docs/brand/` and of the GRUB background, and the GRUB theme naming its files and the ground; the brand SVGs are parsed, not rendered |
| `tests/test_iso_profile.py` | the image's packages (sound, Thunderbird, what connections run on, and no notification daemon), the mirror list and the agent's system-prompt rules for installing and for a replaced kernel, the installer's kernel copy, the stick carrying every file the installer calls, the Super and Alt+Space shortcuts and the names the bar registers them under, Super+Return opening a terminal of its own, and the `layers` animation being off in the skeleton Hyprland config, the user units for agentd and the bar (their restart rules, the start hook and its hand-over of the session's environment), for Mail and for the browser service, the connection service's system unit, its account and its closed state directory, the restore-point pruning settings, the smoke's numbered key requests, its sign-in gate and its use of the units, its picture checks (a wait for a calm guest and up to three tries with more time), its connection checks and its checks of the browser hands, the mail skill and the connect skill, Thunderbird's windows going to a workspace nobody opens, and that a dev session keeps its mail and its connections in scratch folders and the desktop test starts the session bus and the connection service before agentd |
| `tests/test_smoke_hands.py` | the lines of `bombadil-smoke` for the browser hands, taken out of the script and run in bash against the real browser service and a real headless Chromium: they pass on a page that behaves, and they fail when a button that sends is pressed or the mouse takes nothing over |
| `tests/test_installer.py` | the installer and the undo script, run as sourced functions against temporary folders: what is refused, the plan and the password, the stick found from the kernel command line, the kernel, GRUB's settings and its password screen, `fstab`, `crypttab` and the initramfs, what `install/carry.list` brings (the desk's places and what Tips has taught among it), what a refresh keeps and never replaces, the driver sets it adds or takes out again, the record, the recovery key and the log; the scripts pass `bash -n` and `shellcheck` |
| `tests/test_installplan.py` | `src/bombadil/installplan.py`: the plan checked against the carry list and the time zones, a disagreement with the command line refused, the password never part of a plan, the shell assignments quoted, and the disks a person can pick from with the reason for each that is missing |
| `tests/test_driver_sets.py` | `scripts/driver-sets.sh` and the check of `scripts/build-iso.sh` that the driver sets fit the image's kernel and install with no network |
| `tests/test_boot_console.py` | the safe graphics entry, equal to the normal one but for `nomodeset`, and greetd's wait for the graphics driver; the kernel console's colour parameters in the boot entries and the GRUB drop-in, equal to `scripts/console-palette.py`; that greetd keeps Hyprland's start-up text off the console and that Hyprland's own background is the opaque ground |
| `tests/test_config.py` | provider names accepted from `config.toml`, the default model of each provider, the `[models]` and `[effort]` tables and a bare `model`, what `save_choice` changes, and that switching provider keeps the tables |
| `tests/test_snapshots.py` | a turn's restore point is made with snapper's `number` cleanup algorithm, so snapper may prune it |

The tests of Mail are listed under [The tests of Mail](#the-tests-of-mail), those of the desktop test and the ISO smoke
under their own headings above. The tests of the drivers, the keys, the lock and sleep are listed in
[Hardware](../architecture/hardware.md#tests).

## Known gaps

Each of these was verified in the files named. Defects of the product are in
[known-issues](../known-issues.md).

- `cryptography` is imported by `src/bombadil/appkit/native/vault.py` but declared in no extra
  (`pyproject.toml`); 27 tests failed without it on 2026-10-01.
- `tests/test_agentd.py::test_a_stopped_turn_sends_no_more_plan` fails when the parent ignores SIGINT,
  and failed once, on 2026-10-01, in a full run with SIGINT at its default; the second cause was not isolated.
- `tests/test_appkit_native.py::test_agent_talks_to_agentd` can fail: it asserts `provider` as soon as
  `connected` is true, but `Agent` sets `connected` when the socket connects and `provider` only from the
  first `status` message (`src/bombadil/appkit/native/agent.py`). It did not fail in the runs on 2026-10-01.
- `tests/test_appkit_native.py::test_draft_puts_the_words_in_the_pill_and_sends_nothing` can fail when the machine is
  busy, and did once on 2026-12-25 in a whole run: a line that is sent on a connection which closes at once is
  sometimes not read (the App kit rows of [known issues](../known-issues.md)).
- `pillow`, `numpy` and `cairosvg` are imported by `scripts/make-wallpaper.py` and used by two tests in
  `tests/test_wallpaper.py`, but no extra declares them; the tests skip without them.
- `httpx` is imported by `src/bombadil/connect/slack.py` and `src/bombadil/connect/caldriver.py`, and `httpx2` and
  `mcp` by `src/bombadil/connect/mcpconn.py`, and four test files import them at module level
  (`tests/test_connect_slack.py`, `tests/test_connect_mcp.py`, `tests/test_connect_calendar.py` and
  `tests/test_connect_e2e.py`), but no extra declares them (`pyproject.toml`): without them `pytest` ends with four
  collection errors and runs no test (checked on 2026-12-25). GitHub's `suite` job installs both, so it runs those
  files too.
- `tests/test_mcp_server.py` leaves a stand-in server that raises `BrokenPipeError` after its test, which
  pytest reports as a warning in every run. The stand-in browser in `tests/test_signin.py` sometimes leaves
  an `http.client.IncompleteRead` in its `_browse` thread, which pytest reports as a second warning.
- Two tests of `tests/test_agentd_connect.py` fail when they start more than two minutes after pytest has collected the
  file, as they do in a long run: `test_reply_edit_shown_and_press_make_exactly_one_perform_and_a_receipt` and
  `test_a_bar_that_connects_while_a_card_is_open_is_given_it_as_it_is_now`. They push the message `M`, whose time is set
  when the file is imported (`tests/test_agentd_connect.py:47`), and agentd says nothing of a message older than
  `OLD_SECONDS` (120 s, `src/bombadil/connect/watch.py:58`), so the notice they wait for never comes. Seen on 2026-12-25,
  and repeated by making `M` 125 s older; run alone the file passes.
- agentd's handling of a coding tool's hook line has no unit test. No test sends `dev-signal` to a running
  `AgentD` (`src/bombadil/agentd.py:1095`), and none reads the `kind: "dev"` row that `_dev_signals` writes to the
  turn log when a session ends on its own (`agentd.py:1361`) or the line `bombadil history` prints for it
  (`src/bombadil/watch.py:283`). `Dev.signal` is tested on its own in `tests/test_dev.py`, and the desktop test
  sends real hooks through `bin/bombadil-signal`.
- The repository has no pre-commit file. The Packages workflow (`.github/workflows/packages.yml`) runs the packaging
  and release tests, `tests/repo/run.sh` and `docs/tools/check_docs.py` on every pull request and every push to `main`,
  and the whole pytest suite beside them in a job that does not stop a build; the Image workflow, which is started by
  hand from GitHub, boots a test image in the `live`, `install`, `install-encrypted`, `update` and `recover` modes of `scripts/test-vm.sh`. Nothing
  runs ruff, the desktop test or the btrfs kernel VM except by hand, and a fork that wants more has to add it. Nothing
  pins the ruff version either, and the count of findings depends on it.
- No test loads `shell/shell.qml`, `shell/DeskRails.qml`, `shell/HyprCover.qml` or `shell/Wallpaper.qml`
  offscreen. `test_desk_drag_qml.py`, `test_found_qml.py`, `test_notice_qml.py`, `test_rest_qml.py`, `test_welcome_qml.py`, `test_persona_card_qml.py`, `test_connect_cards_qml.py`, `test_today_qml.py`, `test_widgets_card_qml.py`, `test_loop_qml.py` and `test_motion.py` read
  `shell.qml` as text for the few lines they depend on, `tests/test_wallpaper.py` reads `Wallpaper.qml` as text
  (the desktop test checks its pixels), and the smoke has no desk check: its `shot desktop` is a picture that
  nothing asserts on. `HyprCover.qml` does nothing without Hyprland, so the desktop test stands in for the
  windows with `desk cover`, and the part that asks Hyprland where windows are has no automated test. `shell/Notifications.qml`, which imports
  Quickshell's notification module, is loaded offscreen over a stand-in (`tests/qml/quickshell_stub/`), so only the
  desktop test and the smoke see the name on a real bus.
- The browser hands have been tried in a headless Chromium, with real pointer input on sway, and by hand on 2026-12-25 on
  a Hyprland session with the panel in an emulated virtual machine, with a stand-in for the model. They have not been
  tried on real hardware, on a live site or with a live model. The smoke's ten checks run on the image and need no model;
  nothing automated can stand in for the live site and the live model.
- Nothing here has run on a real laptop. A battery, a lid, a backlight, a radio and a graphics chip exist in the tests only as
  made-up `/sys` trees and stand-ins, and the virtual machine has none of them
  ([what only a real laptop can prove](../architecture/hardware.md#what-only-a-real-laptop-can-prove)).
- No test shows the Tips card or the Tips app on a real desk under Hyprland: the desktop test runs both under sway, and the
  smoke has no Tips check.
- `tests/desktop/idle.py` adds up the bar, agentd and the brain and prints sway's share without counting it, so a cost
  that lands on the compositor shows only in the frame rate, and it starts agentd once and never stops it, so the bar's
  reconnect timer is not measured. The smoke's `idle-cpu` judges the middle of three slices, so a loop that is on for under a
  third of the run does not fail it, and no test runs its `idle_share`: it is parsed with `bash -n` and nothing more.
- The header of `scripts/dev-session.sh` says "no snapshots", which holds only on a machine without a snapper
  `root` configuration.
- The VM tools and `scripts/wsl-vm.sh` default `BOMBADIL_TREE` to the literal `/root/Bombadil`, not to the
  checkout they sit in; only `stonecrop` and `lifttrace` use their own checkout.
- The header of `scripts/vm-tools/vmsmoke` says `virtual-display-size` fails on an installed VM that is pinned
  to `RES`. That is out of date: `bombadil-smoke` fails the check only for a `Virtual-` display narrower than
  1280 px, so a 1600x900 pin passes.
- `scripts/run-vm.sh` always passes `-enable-kvm`, and `scripts/vm-tools/scratch-up` does too, so neither runs
  without KVM; `scripts/test-vm.sh` falls back to software emulation.
- `scripts/wsl-vm.sh` has no subcommand that installs without then opening the VM window, so on a host
  without a display the disk is made and the last step fails.
- `scripts/vm-tools/stonecrop` and `lifttrace` are mode 100644, so they do not run directly; the
  docstring of `stonecrop` says a time is drawn under each frame, but the code only prints the times;
  and `lifttrace` lists amber in `COL` but never searches for it, so it does not find a stone that
  needs you.
- `scripts/vm-tools/agentprobe.py` connects to `/run/user/1000/bombadil/agentd.sock`, so `probe` assumes the
  session user has uid 1000, and it replaces every `BANG` in a prompt, not only a leading one.
- `vmwatch` loops while a QEMU named `Bombadil` (its `pgrep` pattern ends in a space) runs, so
  `with-scratch vmwatch` (the scratch VM is named `BombadilScratch`) exits at once when no real VM is
  running, which is the usual case with only the scratch VM up. With the real VM up it keeps taking
  screenshots of the scratch VM until the real one stops.
