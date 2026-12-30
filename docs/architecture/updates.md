# Updates you can watch

> **Status:** Shipped
> **Code:** `src/bombadil/updates/`, `bin/bombadil-update`, `bin/bombadil-updates-check`, `packaging/bombadil/root/usr/lib/systemd/system/bombadil-updates-check.service` and `.timer`, the update's parts of `src/bombadil/agentd.py`, `providers.py` (`Update`), `narrate.py`, `launcher.py`, `procs.py`, `cards.py`, `shell/PillState.qml`, `StatusLine.qml`, `shell.qml`, `tests/test_updates.py`
> **Design:** [Passenger brief, piece 6](../design/passenger-brief.md#6-updates-you-can-watch) and [Bombadil, installed: a life with it](../design/installed-os-brief.md#a-life-with-an-installed-bombadil); decisions [D-1126](../decisions/installed-os-and-updates.md#d-1126) to [D-1138](../decisions/installed-os-and-updates.md#d-1138) and [D-1810](../decisions/installed-os-and-updates.md#d-1810) to [D-1813](../decisions/installed-os-and-updates.md#d-1813)
> **Verified:** 2026-12-25 against the branch that made it. `tests/test_updates.py` runs the program and `agentd` against stand-ins for `pacman`, `checkupdates` and the rest. Real runs in Arch containers, with the packages of an older day and a current mirror, updated 72 and 107 packages from the pill, pressed Esc during the download, during the keys and during the install, and picked up an install whose follower had been killed. Not run: an installed Bombadil computer updating itself from a published channel, and a restart into the updated system. On 2026-12-25 that an update runs with nothing beside it was added from `agentd.py`, and the second `pacman` in `procs.installing` from `tests/test_procs.py`, which was run. On 2026-12-26 the lines that say how the card of updates is opened were changed for [quick settings](quick-settings.md).

Typing "update" updates the computer and shows it happening as one plain line: what it is downloading, what it is installing, and at the end what changed and whether to restart. The same restore point covers all of it, so one Undo takes it back. A passenger should never have to do upkeep, and upkeep should never happen behind their back.

## What the person sees

| When | The line, or the buttons |
|---|---|
| "update", "update now", "update everything", "update all", or Update now on the card of updates | A turn called "Update", with "Saving a restore point" first |
| The same while something else runs, and an ask typed after it | The update waits until what runs has ended. The ask waits behind it, and its chip says "after the update" |
| Looking and downloading | "Looking for updates", "Downloading Chromium, 12 of 214" |
| Installing | "Updating the kernel, 103 of 107", "Finishing up, 3 of 23" |
| The end | "Updated 214 things: Chromium, Hyprland and 4 security fixes. Restart to finish: new kernel." with [Restart]. "Everything is up to date." when nothing waited |
| The end of an update where only Bombadil's own services need the new version | "Updated Bombadil. Restart Bombadil to use its new version; the computer stays on." with [Restart Bombadil] ([below](#restarting-bombadil-and-not-the-computer)) |
| Details | Apps, security fixes, Bombadil, the system and the rest as versions, and anything to merge |
| Esc while downloading | "The update stopped before anything was installed." with [Finish it] |
| Esc while installing | "Finishing the install first: stopping halfway could leave this computer unable to start". It goes on; the end has [Restart and go back] |
| Esc while Arch's signing keys install | The same line; the keys finish and nothing after them starts: "Stopped after updating Arch's keys." with [Finish it] |
| Esc while apps from Flatpak update | "Stopped before the apps from Flatpak finished. The system itself is updated." with [Restart] when one is wanted, and [Finish it] |
| A failure | "The update failed after 84 of 214: ...". Undo and [Restart and go back] take it back; [Finish it] tries again |
| A setup step failed (pacman still ends well) | "... 1 setup step failed (Updating linux initcpios): see Details before you restart." The restart is not asked for; [Restart and go back] comes first |
| A driver that is built on this computer (`dkms`) does not build for the new kernel | The same line: "... 1 setup step failed (Install DKMS modules): see Details before you restart." |
| The battery is under 20% and nothing is plugged in | "The battery is at 6%. Plug this computer in, then update." The system's packages are not installed |
| Arch asks for a step | "... Doing it.", then a turn for the step, then the update, which ends "Arch's step was done first." |
| The AI is resting, signed out or offline and there is a step or something left for it | "... waits until Claude is signed in.", with [Update anyway] for a step |
| **Show** beside the count on the [quick settings](quick-settings.md) card, which a click on the clock opens, or "updates" | A card: "214 updates, 4 of them security fixes", what is ready downloaded, Arch's notes, programs from the AUR and [Update now]. Typed words look again first when the last look is over an hour old, and say how old the answer is when they cannot |
| The same on the live stick | "This is the live system. Install Bombadil to disk to get updates.", and no card |
| "keep it updated every Sunday night" | A routine that runs `bombadil-update` ([Autopilot](autopilot.md)) |

## How it works

"update" is a word the launcher knows, so it needs no AI: `agentd` turns it into the command `!bombadil-update`, which runs like any command turn. It gets a restore point, its output lines become the line above the pill and Undo works as for any turn. It differs from other asks in one thing: nothing runs beside it. It starts when nothing else does, asks typed meanwhile do not overtake it, and the agent turns that go with it run alone too (`AgentD._may_start` and `_next`; [several tasks at once](../design/several-tasks.md#what-starts-and-what-waits)). The program says what it needs `agentd` to know (which phase it is in, what Arch posted, what is left for an agent) in records of their own: lines that start with the character `\x1e`, which are never shown.

```mermaid
flowchart TB
    word["update<br/>(word, card button, routine)"] --> turn["agentd: a turn, one restore point"]
    turn --> look["look<br/>checkupdates, Arch news, room on disk"]
    look -->|"a note asks a step"| news["a turn for the agent<br/>same restore point"]
    news -->|"once, and only if it did the step"| look
    look --> keys["Arch's signing keys first<br/>(when they changed)"]
    keys --> down["download<br/>private lists, Esc ends it"]
    down --> inst["install<br/>a system unit Esc cannot reach"]
    inst --> line["one closing line,<br/>Details, buttons"]
    line -->|".pacnew or AUR left"| after["a turn for the agent<br/>same restore point"]
```

The program (`updates/run.py`) does these in order:

1. **Refuse or join.** It refuses on the live stick, and while an undo waits for its restart (what was installed now would be undone with it). If an update is already installing in its unit, it follows that one instead of starting a second. It stops the quiet look if it is running, which downloads into the same cache. When the lock of the system's package database is held by a `pacman` it refuses; a lock that nothing holds it removes. A `pacman` that works on a private copy of the lists does not count.
2. **Look.** `checkupdates` compares private copies of the package lists with what is installed, so looking never leaves the computer half-synced. Flatpak updates and newer versions of AUR programs are asked for too, before anything is installed, so that nothing slow comes after. With nothing waiting it says so and stops.
3. **Room.** It needs four times the size of the packages plus 1 GiB free, for the download, what it unpacks to and what the restore point keeps of the old files. The sizes are asked with an empty cache named, or the packages the quiet look had fetched would count as nothing.
4. **Arch's news.** A headline since the last update that says a step is needed, about something on this computer, ends the program with status 3 ([below](#arch-news-and-what-is-left-for-the-agent)).
5. **Keys first.** When `archlinux-keyring` or `bombadil-keyring` is among the updates it is fetched with the private lists and installed from the file (`pacman -U`), or the rest could fail its signature checks. No `pacman -Sy` runs without its upgrade, which would leave a computer that the next install can break.
6. **Download.** `pacman -Suw` into its own cache with the private lists. Esc ends it and nothing has changed, except the keys if they were installed, which the line says.
7. **Install.** `pacman -Syu` in the system unit `bombadil-update-install`.
8. **Apps.** Flatpak, for the person and the system. An app that did not update is not counted, and the line says so.
9. **Say what happened.** The count and the names a person knows, whether a restart, a restart of Bombadil or reopening an app is needed, failed setup steps, and Details. Only after the line does it ask the system to count again (`systemd-run --no-block`), so that a slow network costs the update nothing.

`pacman` prints no "12 of 214" when its output is read by a program. The count comes from the list it prints first (`Packages (214) ...`, or the table of `VerbosePkgLists`) and one line per package after it.

### Restarting Bombadil and not the computer

A restart ends whatever runs, a remote control session among it, so it is asked for only when something needs it. When Bombadil's own new version is the only reason ([`RESTARTS`](#extending-it)), the program looks at the files of the `bombadil` package that only a start of the computer (or a new sign-in) reads, before the install and after it: systemd units and drop-ins, udev rules, the initramfs and GRUB parts, `sysusers` and `tmpfiles` lines, NetworkManager settings, what the desktop and the terminal server read as they start (`share/hypr/`, `share/xdg/` and greetd's part) and the lists of units to turn on (`AT_BOOT` in `updates/run.py`). If none changed, the line says to restart Bombadil, with the button **Restart Bombadil**. If one did, or a file cannot be read, or the follower of another turn's install did not see how they were before, the line asks for a restart as before.

A restart that was asked for is owed until the computer has been restarted. The update writes down the id of this start of the computer (`restart_due` in the marker it keeps in `/var/lib/bombadil`, which [undo](restore-points.md) takes back with the update), and while it matches, an update of Bombadil asks for the restart again instead of saying the computer stays on. So does the first update after one made by a version that kept no such note, when that one ran since the computer started. An update that fails part way through writes it too.

**Restart Bombadil** restarts the units that run Bombadil's code: `bombadil-connect` and `bombadil-brain-watch` (system units, with `sudo`), then the brain, the browser service, mail, the idle watch, the prober, the bar and agentd (user units), each with `try-restart`, so a unit that does not run is not started. The computer stays on, coding sessions, jobs and remote control keep running, and the bar is back in a few seconds. A task that runs or is about to would be lost with agentd, so then nothing is restarted: a line with **Restart Bombadil** on it waits above the pill until the task is done (the closing line that had the button is gone by then). A step or a typed ask that only waits for the AI (signed out, resting or offline) cannot run for as long as that lasts, so the press says what restarting drops (`A step waits …`, `Your ask waits …`, `Your ask and a step of the update wait …`), keeps the button, and the next press restarts without it. A setup step that failed keeps the button as well, beside **Restart and go back**. Only the person's press reaches it, as for every button under a closing line.

### Stop cannot reach the install

`pacman` stopped in the middle of an install can leave a computer that does not start. Real `pacman` 7.1 in an Arch container showed why: stopped during the hooks that run before the packages, it had already removed the kernel image from `/boot`, and the hooks that make it again never ran; stopped after the kernel was unpacked, a second run found nothing to do and `/boot` stayed empty; stopped after `openssl`, every later run failed on a file that the package database did not know. Stopping during the download ends with status 130 and changes nothing.

So the install is not a child of the turn. It runs in its own system unit (`systemd-run --wait`), where Stop has no process to signal, with `systemd-inhibit` against shutdown, sleep, the power button, the sleep key and the lid, and with `KillSignal=SIGCONT` so that a shutdown that gets through waits for it. It writes its output to `/var/log/bombadil/update.log`, which the program follows, and its exit status to `update.status`. While it runs:

- Esc and "stop" say why the update goes on, and the closing line offers to go back.
- The word "sleep" and the sleep key do nothing (`bombadil-sleep` says why), a press of the power button does nothing, and a laptop that is closed stays awake until the packages are in, on battery too.
- "undo", "redo", "restart" and "shut down" say that a package is installing and do nothing, for any `pacman` that has begun to install, not only the update's.
- Stop on a turn that is not the update (an agent that ran `bombadil-update` itself) ends the turn and says the update it started is still installing.
- Stop of any `pacman` that has begun to install, in any turn, waits for it (`procs.installing()` reads `pacman`'s own log, however long the run, also when a second `pacman` that was refused the lock has written its own line under it). A shell waiting for that `pacman` is held still and then killed, so that the next command of its line (`&& reboot`) never starts, and a second install that a program starts is waited for too. A shell that is reading what `pacman` writes, as in `$(...)`, is left running.

Arch's signing keys are the one install that can be followed by more work, so Stop pressed during them is kept and applied before the download starts.

A battery that runs out in the middle is the one thing that would still stop it. So with less than 20% left (`LOW_BATTERY`) and no cable the system's packages are not installed. The update looks before it asks for Arch's step, before the keys and again after the download, so only the keys can be in when it stops. A step of Arch's that was just done is written down first. An update of nothing but Flatpak apps does not look. The two batteries of one laptop count together (`awake.battery_left`), and a computer that does not say how full its battery is goes on.

If the program that follows the install dies (the turn is lost, `agentd` restarts), the install goes on; the next `bombadil-update` finds the unit and follows it to the end.

### Arch news and what is left for the agent

The news feed is read only to find a note whose headline asks for a step (for example "requires manual intervention") about a package on this computer, or about none in particular, and dated after the last update. A note that only says to update, or names a package that is not installed, does not stop anything.

"The last update" is the mark the update leaves in `/var/lib/bombadil/updated.json`, which is inside the restore point. `pacman.log` is not, so after an undo it still tells of the upgrade that is gone; the log is read only when there is no mark. The installer writes the first mark, with the day the image was made (read from the image's own package database) and not the day of the install: a note from between the two is about packages that this computer still has as they were (`record` in `bombadil-install`).

```mermaid
sequenceDiagram
    participant A as agentd
    participant P as bombadil-update
    participant M as the agent
    A->>P: !bombadil-update
    P-->>A: record: news, exit 3
    A->>M: turn "Update: the step Arch asks for"
    Note over A,M: same restore point, the note fenced as untrusted text
    M-->>A: done, or "UPDATE: WAIT" and what the person must decide
    A->>P: !bombadil-update --news-done <keys>
    P-->>A: the update, as usual
```

The rules that keep this from going wrong:

- **Nothing Arch wrote is in a command.** A note's id (which has commas, and could hold anything) is turned into a 16-digit hash, and only `all` or such hashes are accepted after `--news-done`. Anything else typed after the word is an ordinary command.
- **The update behind the step runs only if the step was done.** A stopped turn, a failure, "UPDATE: WAIT", a cancelled sign-in or anything else that ends the step's turn takes the update out of the queue, and [Update anyway] is offered.
- **There is never a second turn for a note.** If the update still finds a note, it says so and stops.
- **The note is read, not obeyed.** It is text from the web, so the prompt says it is to be read, the turn's reads are recorded as "Arch's news" (which marks later steps as coming after outside text), and the step is made under the same restore point as the update.

With no AI ready the step's turn and the update wait in the queue like any other ask, the closing line says until when, and [Update anyway] drops the step. A routine's update keeps these turns out of the person's conversation: they start a conversation of their own, are not counted as the person's words, and have no hands in the browser, since nobody watches them. The turns of an update the person asked for may use the browser, and never take it back from the person when they have it ([browser hands](browser-hands.md#who-has-the-browser)).

After the install, new default settings left beside yours (`.pacnew` files), programs built from the AUR that have newer versions, and setup steps that failed go to one more agent turn on the same restore point. When the AI is not ready, that turn waits and takes a restore point of its own, and the line says so. For an AUR program the agent runs `bombadil-update aur-diff NAME`, which prints the build recipe or what changed since the last commit built here, as text whatever the files hold, and only then `bombadil-update aur-build NAME COMMIT`, which builds exactly the commit that was read, with git's hooks off ([D-1136](../decisions/installed-os-and-updates.md#d-1136)). A recipe too long to show whole is not offered for building until it has been read whole. A routine's update builds nothing from the AUR: nobody is there, so it names what has newer versions.

Firmware is never part of an update. The agent runs `fwupdmgr` only when asked for firmware, as a step of its own, and `fwupdmgr` writes are red steps that say they cannot be undone ([D-1138](../decisions/installed-os-and-updates.md#d-1138)).

### The quiet look

`bombadil-updates-check.timer` runs a few minutes after a start and every six hours. It does not run on battery or on the live stick; on a metered link it counts without downloading. It downloads ahead into `pacman`'s cache with private lists (root's are in `/var/cache/bombadil/checkup-db`, the person's in `~/.cache/bombadil/checkup-db`, never under a name in `/tmp` that another account could make first), counts packages, security fixes (`arch-audit`), Flatpaks, AUR programs and Arch notes, and writes `/var/lib/bombadil/updates.json`. A look that a sleeping laptop missed runs as it wakes, so it first waits up to a minute for the network (`nm-online`). A look that cannot reach the servers leaves the last answer. It installs nothing. The count on the quick settings card, the card of updates and the welcome line read the file; "hold everything" stops the timer with the others ([Autopilot](autopilot.md)).

## Interfaces other pieces depend on

| Name | What it is |
|---|---|
| `bombadil-update` | The update. Exit 0 done or nothing to do, 1 failed, 3 Arch asks a step first, 130 stopped. `--news-done KEYS\|all` goes on past notes; `aur-diff NAME` and `aur-build NAME COMMIT` are the AUR steps |
| `bombadil-updates-check [--no-download]` | The quiet look |
| Records on stdout, when `BOMBADIL_UPDATE_RECORDS=1` | `{"phase": "look"\|"download"\|"install"\|"done"\|"apps", "restart": [...], "reload": bool}`, `{"changed": true}`, `{"detail": "..."}`, `{"news": [...], "args": "!bombadil-update --news-done ..."}`, `{"receipt": {...}}`, `{"aur": [...]}`, `{"nothing": true}`, each a line that begins with `\x1e` + `rec ` |
| Prompts | `!bombadil-update`, `!bombadil-update --news-done all` and `--news-done` with 16-digit hashes are update turns; anything else that only starts that way is an ordinary command |
| Messages to `agentd` | `{"type": "updates"}` (**Show** was pressed on the quick settings card); `{"type": "offer", "turn": n, "id": "restart"\|"reload"\|"back"\|"finish"\|"anyway"}` (a button under a closing line; only the person's) |
| `turn_end` | Gains `offers`: up to two `{id, label, primary}` |
| The card | A `list` card with `id` "updates" and `source` "updates"; its row button sends `card_action` with `action` "update" |
| Launcher words | "update", "update now", "update everything", "update all"; "updates", "check for updates", "check updates", "show updates", "any updates" |

## Where state lives

| What | Where |
|---|---|
| What the last quiet look found | `/var/lib/bombadil/updates.json` |
| Its private package lists | `/var/cache/bombadil/checkup-db` (the quiet look), `~/.cache/bombadil/checkup-db` (the update) |
| The install's output and exit status | `/var/log/bombadil/update.log` and `update.status` |
| When the system was last updated, notes dealt with | `/var/lib/bombadil/updated.json`, which undo takes back |
| AUR commits built | `~/.local/state/bombadil/update.json` |
| The install | the transient system unit `bombadil-update-install.service` |

The variables `BOMBADIL_UPDATE_LOG_DIR`, `BOMBADIL_PACMAN_LOG`, `BOMBADIL_PACMAN_LOCK`, `BOMBADIL_NEWS_FEED`, `BOMBADIL_AUR_RPC`, `BOMBADIL_AUR_GIT`, `BOMBADIL_UPDATES`, `BOMBADIL_UPDATED`, `BOMBADIL_LIVE_MARKER`, `BOMBADIL_MODULES`, `BOMBADIL_PROC`, `BOMBADIL_FREE_BYTES` and `BOMBADIL_UPDATE_NO_UNIT` point the two programs somewhere else, for tests.

## Principles it keeps

- [The person sees what the machine does](../principles.md): the line names what is being downloaded and installed, and Details has every version. No terminal or `pacman` screen shows.
- [Full access is made safe by undo](../principles.md): one restore point covers the update and the turns that go with it, and nothing else runs on it. The trap: a turn that installs before the point is taken, or a second point between the steps, breaks "one Undo".
- [Nothing runs on its own that the person cannot see and stop](../principles.md): the quiet look only downloads and counts, it is listed with the machine's timers, and installing takes the person's word or a schedule they gave.
- [Other people's words are data](../principles.md): Arch's notes and AUR recipes are read, never obeyed, and an agent builds only the commit it read.

## Extending it

- **A setup step that fails without `pacman` saying so:** match its line in `Update._line` in `updates/run.py`, as `DKMS_FAILED` does for a driver that does not build for the new kernel. Arch's `dkms` hook ends well either way.
- **A new restart reason:** add the package and its words to `RESTARTS` in `updates/run.py`. The first two that match are said.
- **A new file of Bombadil's that only a start of the computer reads:** make sure its folder is in `AT_BOOT` in `updates/run.py`, or an update that changes it offers to restart Bombadil and the change waits.
- **A plain name for a package without a desktop file:** add it to `NAMES` in `updates/pacman.py`.
- **A new source of updates** (another package manager): list it in `updates/waiting.py`, count it in `check.py`, and run it in `run.py` after `pacman`. Anything that must not be interrupted goes in a unit of its own, as `pacman` does.
- **A new thing for the agent after an update:** add it to the receipt in `run.py` and to `followup_prompt()` in `updates/turn.py`, and mark its text as outside text if it is.
- **A new button:** add it to `updates/turn.py`, handle it in `AgentD._offer`, and keep the label plain.

## Tests

`tests/test_updates.py` covers the reading of `pacman`'s lines, Arch's news, the card, the closing line, the narrator's words, the battery, a driver that does not build, the program end to end against stand-in `pacman`, `checkupdates`, `arch-audit`, `sudo`, `systemctl`, `busctl` and `vercmp`, the quiet look, the AUR diff and build, and `agentd`: the turn, Stop at each phase, the news chain, the follow-up, "Restart and go back" and the card of updates. `tests/test_pill_qml.py` covers the buttons and the clock, `tests/test_procs.py` when `pacman` counts as installing, and `tests/test_packaging.py` and `tests/test_vm_harness.py` the units.

```sh
pytest tests/test_updates.py tests/test_procs.py
pytest tests/test_pill_qml.py -k "update or clock or buttons"
```

## Known gaps

- No installed Bombadil has updated itself from a published channel yet, and no run has restarted into the updated system. The VM smoke checks that the timer is enabled and does not run an update.
- A shutdown that gets past the inhibitor waits up to twenty minutes for `pacman` and then stops it (`updates/run.py`, `TimeoutStopSec`).
- The kernel's old modules stay until a restart because of `kernel-modules-hook`; a computer without it could not load a driver after a kernel update until it restarts.
- A held update (`IgnorePkg`) or a partial upgrade is not offered; every update is a full one.
- The update does not update the AI command-line tools, which are installed with `npm` and not by `pacman` ([known issues](../known-issues.md)).
- That a step Arch asked for was done is the agent's word; only "UPDATE: WAIT" holds the update back.
- An update made by hand with `pacman` leaves the mark of the last update behind, so notes since then are asked about once more.
- A mirror that is behind can be missing a package that the lists name; the download fails, nothing changes, and it is tried again next time.
- A download that fails leaves what it did get in the cache for the next try (`updates/run.py`, `download()`).
