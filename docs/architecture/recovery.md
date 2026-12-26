# A start that fails puts itself back

> **Status:** Shipped. On `main`: GRUB counts the starts, shows its menu after one that did not work and goes back by itself after two; the restore point of each start that worked and the list of the newest changes; the swap in the initramfs; the note and the one line on the desktop; and the card that shows the disk's recovery key once. Not built: the stick's Repair screen, a way to pick any old restore point from the boot menu, and the rescue page on tty2.
> **Code:** `packaging/bombadil/root/etc/grub.d/12_bombadil_recovery`, `packaging/bombadil/root/usr/bin/bombadil-grub-config`, `packaging/bombadil/root/usr/lib/initcpio/install/bombadil-recovery`, `packaging/bombadil/root/usr/lib/initcpio/bombadil/`, `packaging/bombadil/root/etc/mkinitcpio.conf.d/zz-bombadil-recovery.conf`, `packaging/bombadil/root/usr/lib/systemd/system/bombadil-boot-snapshot.service`, `bombadil-boot-ok.service`, `bombadil-restore-points.path` and `.service`, `packaging/bombadil/root/usr/share/libalpm/hooks/bombadil-boot-menu.hook`, `packaging/bombadil/root/usr/bin/bombadil-rollback`, `src/bombadil/recovery.py`, `src/bombadil/recovery_key.py`, `src/bombadil/recovery_card.py`, `shell/RecoveryCard.qml`, `bin/bombadil-boot`, `bin/bombadil-recovery-key`
> **Design:** [Installed OS brief, piece 8](../design/installed-os-brief.md#after-these-in-order) and [piece 3](../design/installed-os-brief.md#after-these-in-order) for the recovery key, [UX brief, a bad boot rolls itself back](../design/ux-brief.md#when-it-goes-wrong)
> **Verified:** 2026-12-25 by the tests in [Tests](#tests). The VM run `MODE=recover` of `scripts/test-vm.sh`, which breaks a real installed system and watches it go back, is described in [VM testing](../contributing/vm-testing.md). On 2026-12-25 what restore points shared by turns that ran together mean for the menu and the note was added from `recovery.py` and `tests/test_recovery.py`, which was run.

A computer that does not start is the one failure the person cannot ask Bombadil to fix. So Bombadil counts its own starts, on the EFI partition that no undo changes, and when two in a row did not reach the desktop it goes back, by itself, to before the newest change. It needs no model, no network, no desktop and no part of `agentd` ([recovery never goes through the part that broke](../principles.md#recovery-without-the-broken-part)).

The same page covers the disk's recovery key, which is the other half of getting back into an installed computer.

## What the person sees

| What happens | What they see |
|---|---|
| Every ordinary start | Nothing new. GRUB asks for the disk's password as before and the desktop opens. |
| One start did not reach the desktop | The next start shows the boot menu for 10 seconds, with the usual entry first and, under it, the ways back. Doing nothing starts as usual. |
| Two starts in a row did not | The menu shows for 10 seconds and "Go back to before: install nvidia-open" is already chosen. Doing nothing goes back. |
| The computer went back | The desktop opens with one line above the pill, for example "Bombadil did not start, so it went back to before “install nvidia-open”. Your files stayed as they are." It stays until they put it away, and comes back if other lines pushed it off. |
| It went back over something that runs on its own | The same line ends "Paused in Autopilot: update the computer." That item does not run until the person resumes it. One that could not be paused is named first ("Could not pause: …") and tried again at the next start. |
| The way back did not work | The system starts as it was, and the line says so. |
| Nothing is left to try | The menu waits 30 seconds and the person chooses. |
| A start with safe graphics that reaches the desktop | Nothing new. It does not count as failed, and it does not become "the last start that worked" either, because the usual start may be what a change broke. |
| First installed start of an encrypted disk | A card shows the recovery key as eight groups of letters, joined by hyphens as they are typed, and as a QR code, with "I saved it" (a photo counts) and "Later". |

Only the system goes back. The home folder is on its own subvolume and keeps its files, and the system that was there before the way back is kept as `@.undone-<time>`, so `sudo bombadil-rollback undone` puts it back. The files those turns changed can still be put back afterwards: `undo` takes them a restore point at a time, the turns that ran together at once ([undo for your own files](home-undo.md)). When the first way back does not start either and a second one follows, the root the first one put in is kept as `@.tried-<time>` instead, so `undone` still gives back the system the person had.

## How it works

```mermaid
flowchart LR
    GRUB["GRUB: 12_bombadil_recovery counts the start in grubenv"] -->|"an entry with bombadil.rollback=N"| KERNEL["that restore point's own kernel and initramfs"]
    KERNEL --> SWAP["initramfs: bombadil-rollback.service swaps @ for snapshot N"]
    SWAP --> SYSTEM["the system starts"]
    GRUB -->|"a usual start"| SYSTEM
    SYSTEM --> EARLY["bombadil-boot early: note what was undone, take a picture of the system"]
    EARLY --> WATCH["bombadil-boot watch: desktop up for 15 s means this start worked"]
    WATCH --> ENV["grubenv: count back to 0, the picture becomes the last good start"]
    ENV --> GRUB
    WATCH --> ARGS["boot-args.env: the kernel line of this start"]
    ARGS -->|"the ways back boot with it"| GRUB
    CHANGES["a turn makes a restore point"] --> LIST["bombadil-restore-points.path: bombadil-boot note"]
    LIST --> ENV
```

### Counting the starts

GRUB has no arithmetic, so the count is a small state machine over one variable, `bombadil_try`, in `grubenv` (a 1 KiB block on the EFI partition, written in place). GRUB sets the next value before it starts the kernel; a start that works sets it back to `0`.

```mermaid
stateDiagram-v2
    [*] --> zero: installed, or a start that worked
    zero: bombadil_try = 0, starts as usual
    one: 1, this start is being tried
    two: 2, the menu shows 10 s
    three: 3, the newest change is taken back by itself
    four: 4, the last good start by itself
    stuck: 4 again, the menu waits 30 s
    zero --> one: power on
    one --> zero: desktop came up
    one --> two: power on again
    two --> zero: desktop came up
    two --> three: power on again, a change to take back
    two --> four: power on again, no change, a good start
    three --> zero: desktop came up
    three --> four: power on again
    four --> zero: desktop came up
    four --> stuck: power on again
```

Details that keep the count honest:

- **GRUB counts only when this system can answer it.** The file `/var/lib/bombadil/recovery/armed` must exist in `@` and `grubenv` must be there. Without them nothing is counted, so a system from before this piece, or one that `bombadil-boot off` turned off, can never go back by mistake. The file is written by the running system, before the desktop (`bombadil-boot early`), so a new install's first start is not counted, nor is any start after it until one has got that far.
- **Opening the disk comes first.** GRUB opens the encrypted disk before the count, so a password that was never typed is not a failed start.
- **A restart on purpose does not count.** If the computer is shut down within 30 seconds of power-on, `bombadil-boot watch` gets SIGTERM and takes one step back. A start that went back to a restore point (`bombadil.rollback=` on its kernel line) is set to 0 instead: the system it put in has not failed yet, and one step back would leave the next start to go back again.
- **A start that was never meant to reach a desktop does not count.** A rescue or text target on the kernel line resets the count.
- **Turning it off stays off.** `bombadil-boot off`, `recovery = false`, or disabling `bombadil-boot-ok.service`: at that start `early` removes the armed marker and sets the count back, so nothing counts where nothing would set the count back. `off` is kept in `/var/log/bombadil/`, which no undo changes, until `bombadil-boot on`.
- **Safe graphics is neither.** Its kernel line carries `bombadil.safe=1`: reaching the desktop sets the count back, and the last good start stays as it was.
- **A kernel that is gone goes back at once.** When `12_bombadil_recovery` writes the menu it notes the kernels in `/boot` that have their start image (`vmlinuz-linux` with `initramfs-linux.img` on a Bombadil as installed). When not one of them is left, not empty, in `@`, no start can work: the power going while `pacman` installs the kernel leaves it so ([updates](updates.md#stop-cannot-reach-the-install)). GRUB then takes a start counted 1 or 2 as the third, so the menu shows for 10 seconds and the newest change is taken back by itself. Each way back loads its own restore point's kernel, so that one is there. The names are not written down by heart: a computer moved to another kernel, with its menu written again, would otherwise be put back at every start.

### What the menu offers

`bombadil-grub-config` writes `grub.cfg`, and the script `/etc/grub.d/12_bombadil_recovery` adds these entries. Each is shown only while its variable names a restore point, and each loads that restore point's own kernel and initramfs, from `/@snapshots/N/snapshot/boot/`, so kernel and modules always match.

| Entry id | Title | Variable | GRUB picks it by itself |
|---|---|---|---|
| `bombadil-step` | Go back to before: *label* | `bombadil_t1`, `bombadil_l1` | after two failed starts |
| `bombadil-step-2`, `bombadil-step-3` | Go back to before: *label* | `bombadil_t2`, `bombadil_t3` | never |
| `bombadil-good` | Go back to the last start that worked (*day and time*) | `bombadil_good`, `bombadil_good_at` | after three |
| `bombadil-prev` | Go back to an earlier start (*day and time*) | `bombadil_prev`, `bombadil_prev_at` | never |

The newest changes are the restore points a turn made (`turn:` in their description) after the last good start, newest first, up to three. A turn that changed nothing is left out, and so is everything an earlier undo already took back, because going back to it would put the change in again. A routine that runs a command always counts as a change, because a script can change the system without saying so. A restore point is matched to its turn by its number and by the turn's: after a refresh the restore points are numbered from one again while the turns are not, so an old row never stands for a new restore point. Turns that [ran together](../design/several-tasks.md#restore-points-and-undo) share one restore point. It is offered under the first one's words, counts as a change when any of them changed something or left no row, and going back to it takes all of them back. A label is at most 40 characters of plain ASCII (accents are folded, so "é" reads as "e"), so GRUB's font can draw it and nothing in it can break the script.

The labels are what the person asked for, so they are not in `grubenv` on the EFI partition, which anyone holding the disk can read. They are in a second block of the same form, `/var/log/bombadil/boot-menu.env`, inside the encrypted disk, which GRUB loads after the password has opened it.

**The ways back boot with the kernel line that last worked**, not with what `grub.cfg` says now. A change that broke a start may be a kernel argument, and `grub.cfg` on the EFI partition is written by the system that is being left. When a start is marked good, `watch` keeps its kernel line, without what GRUB adds for one start (`root=`, `rootflags=`, `bombadil.rollback=`, `bombadil.auto=`, `bombadil.safe=`), in a block of its own, `/var/log/bombadil/boot-args.env`. Each entry uses it after `root=... rw rootflags=subvol=@`, and falls back to the line `grub.cfg` was written with when there is none. GRUB splits it at spaces, so a line with quotes or a backslash in it is not kept.

### The swap

`mkinitcpio` gets the hook `bombadil-recovery` from the drop-in `zz-bombadil-recovery.conf`. The hook adds `btrfs`, coreutils' `mv` (busybox's cannot exchange two names in one step) and `bombadil-rollback` itself to the initramfs, and a unit that runs after the root device appears and before it is mounted. The unit does nothing unless the kernel line has `bombadil.rollback=N`, never stops the start, and leaves a small file in `/run` that says whether it worked. It calls `bombadil-rollback --way-back`, which leaves the marker `var/lib/bombadil/recovery/untried` in the root it puts in; `watch` deletes it once the desktop is up, and a root set aside while it still has it is named `@.tried-<time>`. It also leaves `initrd-ready` there, which tells the started system that its initramfs can do a way back.

The alpm hook `bombadil-boot-menu.hook` writes `grub.cfg` again when a package update changes the script or the kernel line, and the initramfs is rebuilt by mkinitcpio's own hook because the package's files under `usr/lib/initcpio/` changed.

### The half that runs on the started system

`src/bombadil/recovery.py`, run as root by `bombadil-boot`:

| Command | Unit | What it does |
|---|---|---|
| `early` | `bombadil-boot-snapshot.service`, before greetd | If the initramfs just did a way back, writes `note.json` and the undo marker. Deletes pictures no start turned out good for. Takes a restore point called "Bombadil started" and, where `bombadil-boot-ok.service` is enabled and the way back is on, arms the count; where not, disarms it. |
| `watch` | `bombadil-boot-ok.service` | First writes `grub.cfg` again if this root was just swapped in (below). Then waits up to 30 minutes for the desktop: Hyprland answers, the bar has a surface on a screen and `agentd` answers `bombadil status`. Held for 15 seconds (90 with no screen, a closed lid), the start is good. |
| `note` | `bombadil-restore-points.service`, started when `turns.jsonl` or `/.snapshots` changes | Writes the newest changes into `grubenv`. |
| `off`, `on`, `status` | by hand | Turn the automatic way back off until `on`, turn it on again, or print the variables. |

The picture taken at the start becomes "the last start that worked" only if it can be gone back to: its own kernel, its initramfs with the hook, and the unit that marks a start good. The one before it stays as "an earlier start" when something changed in between.

**The menu is written from the root that is put in.** `grub.cfg` lives on the EFI partition, which no swap touches, so it is still as the other root wrote it: a kernel argument that a way back took away would stay on the usual entry, and one that `undone` brought back would be missing from it. Every `bombadil-rollback` therefore leaves `menu-due` in the root it puts in, and `watch` writes the menu from that root and then removes the marker, so a write that failed or was cut short is asked for again at the next start. It is not done in `early`, which the desktop waits for and which is stopped after 30 seconds. The first start after a swap still boots with the line the menu had; the one after it has that root's own.

`bombadil-grub-config --if-installed`, which pacman's hook runs, writes nothing after an undo until the restart: `/` is then the root that was put away, and a menu written from it would start it again. A refresh that is put back (`bombadil-rollback refresh`) removes the armed marker, because the menu names restore points by number and these are another set of them.

### After a way back

`note_way_back` writes `/var/lib/bombadil/recovery/note.json`: whether it worked, whether GRUB chose it by itself, the restore point, its label or its day and time, and the prompts of the turns it took back. It also writes the undo marker `launcher.py` reads, with the restore point marked `owed`: the next `undo` first puts back the files of the turns that were taken back, one restore point at a time, and only then goes further back, instead of rolling the system to what was just taken away. It keeps as `filed` the turns whose files an earlier `undo` had already put back (`recovery.put_back_already`), so that the next one does not go over them again. `agentd` turns the note into one `recovery` notice that stays until the person puts it away, and tells the model on the next turn what happened, which turns' changes are gone (of turns that shared a restore point it names the first), and how to bring them back if asked. When other notices push the line off, it is posted again as soon as one of them ends.

**What runs on its own is paused.** [Autopilot](autopilot.md) keeps its promises, watchers and routines in the home folder, which a way back does not change, so a routine whose run broke the start would break it again the next night. Before `agentd` looks at any routine's time, it pauses:

- a routine whose run, in a turn that was taken back, changed the system or did something that cannot be undone, and a routine whose own command ran there;
- a routine, or a watcher or promise with a command of its own, that a turn since the restore point set up, also a turn that itself changed nothing. A promise that only reminds and a watcher that only tells are left alone;
- a routine whose run was cut off (the power went, the start hung) just before a taken-back restore point was made. It has no row in the log, so what it did is not known. `last.json` says `unfinished` from the start of a run until the run says how it went, which also covers one the person stopped.

It does this once for each way back and keeps the names in `~/.local/state/bombadil/recovery-held`, so what the person resumes stays resumed. What could not be paused is kept there too and tried again at the next start. The line names what is paused at that moment, cut to fit a notice with the count of the rest, and the model is told the whole list. Paused and not stopped: the person can resume one, and `bombadil-rollback undone` can bring the system back.

A root put in by hand may carry the note of an older way back. An `undo` by number gets the running system's note instead, so a line not yet put away is still said after the restart; `undone` and `refresh` empty it unless it says what the running system's says, as when an undo is cancelled before the restart. Either way an older way back is not said, or acted on, a second time.

### The recovery key

An encrypted install has three ways in: the password, a key file in the initramfs, and a recovery key made with `systemd-cryptenroll`. The installer keeps the recovery key in `/var/log/bombadil/recovery-key` (mode 0600, root), which is inside the encrypted disk and on the `@log` subvolume, so no restore point ever holds it and no undo brings it back.

```mermaid
sequenceDiagram
    participant I as bombadil-install
    participant D as agentd
    participant K as bombadil-recovery-key (sudo)
    participant B as bar
    actor P as Person
    I->>I: enroll the key, keep it in /var/log/bombadil
    D->>K: status, a few seconds after the bar connects
    K-->>D: encrypted and pending
    D->>K: show
    K-->>D: the key and its QR code
    D->>B: recovery_key message, to the bar only
    B-->>P: card with the key and QR code
    P->>B: "I saved it"
    B->>D: recovery_saved
    D->>K: saved
    K->>K: delete the file
```

- The card comes at every start until the person says "I saved it". "Later" puts it away until the next start. The words "recovery key" and "new recovery key" bring it back; "new recovery key" makes a fresh one with `systemd-cryptenroll`, and the old one stops working. "new recovery key?" with a question mark is a question for the model and makes nothing.
- The key goes only to the person's own bar: a client that said it is the bar and is not a process of an agent's turn. It is in no event, notice, log, state file or note to the model. The words are refused from a turn, a `local` button message never makes or shows a key, and the card's two buttons name the card they are on, so a press on a replaced key does not delete the new one.
- The card is put away while a turn runs, so a screenshot does not catch it.
- This is a rule with a check and not a wall: while the person's account has passwordless `sudo`, any program running as that account could read the file before the person deletes it ([security model](../security-model.md)).

## Interfaces other pieces depend on

| Thing | What it is | Who uses it |
|---|---|---|
| `grubenv` variables `bombadil_try`, `bombadil_good`, `bombadil_good_at`, `bombadil_prev`, `bombadil_prev_at`, `bombadil_t1`..`t3` | the count and the ways back | GRUB script, `recovery.py` |
| `boot-menu.env` variables `bombadil_l1`..`l3` | the words of the newest changes | GRUB script, `recovery.py` |
| `boot-args.env` variable `bombadil_args` | the kernel line of the last start that worked | GRUB script, `recovery.py` |
| Kernel arguments `bombadil.rollback=N`, `bombadil.auto=1` | which restore point to put back, and whether GRUB chose it | initramfs unit |
| Kernel argument `bombadil.safe=1` | this start is the safe graphics one | `/etc/grub.d/11_bombadil_safe_graphics`, `recovery.py` |
| `/run/bombadil-recovery/initrd-ready`, `rolled-back`, `candidate` | what this start's initramfs can do and did, and the picture taken | `recovery.py` |
| `/var/lib/bombadil/recovery/armed`, `note.json` | GRUB counts; what the last way back undid (`ok`, `auto`, `kind`, `label`, `when`, `undone`, `turns`, `routines`) | GRUB script, `agentd` |
| `/var/lib/bombadil/recovery/untried` | a way back put this root in and it has not reached the desktop | `bombadil-rollback`, `recovery.py` |
| `/var/lib/bombadil/recovery/menu-due` | this root was just swapped in: write the boot menu from it | `bombadil-rollback`, `recovery.py` |
| `bombadil-rollback N`, `--device DEV N`, `--way-back`, `undone` | the swap, from the initramfs, from the stick or by hand | initramfs unit, Repair on the stick (designed) |
| `recovery_key` message (`card`, `key`, `qr`, `again`, `problem`) and the bar's `recovery_saved`, `recovery_later` (each with `card`) | the card | `shell/PillState.qml`, `RecoveryCard.qml` |
| `recovery = false` in `/etc/bombadil/config.toml` or the person's config, or `bombadil-boot off` | no automatic way back | `recovery.py` |

## Where state lives

| What | Where | Survives an undo |
|---|---|---|
| The count, the ways back | `/efi/grub/grubenv` | yes, the EFI partition is outside every restore point |
| The words of the newest changes | `/var/log/bombadil/boot-menu.env` in `@log` | yes |
| The kernel line that last worked | `/var/log/bombadil/boot-args.env` in `@log` | yes |
| Which turns shared a restore point | `~/.local/state/bombadil/stretches.json`, written by `agentd` and read beside `turns.jsonl` | yes |
| What was paused after a way back, and what could not be | `~/.local/state/bombadil/recovery-held` | yes |
| `bombadil-boot off` | `/var/log/bombadil/recovery-off` in `@log` | yes |
| The armed marker, the note | `/var/lib/bombadil/recovery/` in `@` | goes back with the system (the marker is written again at the next good start) |
| Whether the person read the line | `~/.local/state/bombadil/recovery-seen` | yes |
| The recovery key, until saved | `/var/log/bombadil/recovery-key` in `@log` | yes |
| The system from before a way back | `@.undone-<time>` in the btrfs top level; `@.tried-<time>` for a root a way back put in that never started | yes, pruned by nothing yet ([known issues](../known-issues.md)) |

## Principles it keeps

- [Recovery never goes through the part that broke](../principles.md#recovery-without-the-broken-part): GRUB, a shell script in the initramfs and a small Python program. No model, network, desktop or `agentd`.
- [Full access is made safe by undo](../principles.md): the worst outcome of any change is a restart, or two.
- [The person is a passenger and sees what the machine does](../principles.md): a way back that happened by itself says so, in words, on the screen.
- [Nothing the person cannot see and stop](../principles.md): the menu is shown before any automatic step, and `recovery = false` turns it off.

## Extending it

- **A new way back.** Add a variable to `recovery.py`, an `entry` line to the GRUB script and a row to the table above. Every entry must load a kernel and initramfs from the restore point itself.
- **What counts as a good start.** `Recovery.look` decides it. A check added there must be true on every computer, including one with no screen, or a healthy computer will go back.
- **Another disk layout.** The GRUB script and the hook both assume the root is the subvolume `@` and restore points are under `@snapshots` ([installed OS](installed-os.md)). Both exit without doing anything when that is not so.

## Tests

| File | What it proves |
|---|---|
| `tests/test_recovery.py` | The GRUB script's output with a stand-in library, the state machine run in bash, `recovery.py` against a stand-in machine (a restore point that tasks shared included), the units and the initramfs script |
| `tests/test_recovery_key.py` | Reading, migrating, showing, saving and renewing the key with stand-ins for `qrencode` and `systemd-cryptenroll` |
| `tests/test_recovery_card.py`, `test_recovery_card_qml.py` | What `agentd` sends and to whom, the line after a way back, and the card drawn off screen (the QR code is checked square for square) |
| `tests/test_routines.py` | What a way back pauses in Autopilot, what it leaves, a cut-off run, a pause that fails, and that it does so once |
| `tests/test_installer.py` | Where the installer keeps the key, a refresh that moves an old one, `bombadil-rollback undone` and `--way-back`, and what every swap leaves in the root it puts in |
| `scripts/test-vm.sh MODE=recover` | A real installed system whose desktop is broken, with a kernel argument added, restarts until GRUB takes the change back, boots without the argument, and the line says so ([VM testing](../contributing/vm-testing.md)) |

## Known gaps

- A start that hangs before GRUB, or a disk that will not open, is outside this piece: the stick's Repair (designed) is for that.
- A kernel line with quotes in it (`acpi_osi="Windows 2015"`) is not kept, so the ways back then use the line `grub.cfg` was written with, which the change that broke the start may have written.
- A way back pauses in Autopilot by what the turns recorded. A routine whose run was not seen to change the system (an AI run whose commands the narrator did not count) is not paused.
- The first start after a way back or `undone` boots the usual entry's kernel line as the menu had it. A system that needs an argument of its own to reach the desktop gets it from the restart after.
- `bombadil-rollback undone` puts the system back and leaves paused items paused.
- The menu offers the three newest changes and two good starts, not every restore point.
- A restore point that several turns ran on is named after the first of them, in the menu, on the line after a way back and to the model, though going back takes all of them.
- The count is on the EFI partition, so someone who can write that partition can change it. It only chooses which of the computer's own restore points starts.
- Only the system goes back. A start that fails because of a file in the home folder (the person's own Hyprland or shell setting, say) is not fixed by it: the computer still goes back after two, and `sudo bombadil-rollback undone` puts the newer system back. A mistake in the syntax of the person's `config.toml` no longer stops `agentd`; the file is skipped with a warning.
- Disabling both `bombadil-boot-ok.service` and `bombadil-boot-snapshot.service` by hand leaves the armed marker in place, so GRUB keeps counting with nothing to set the count back. Turn it off with `bombadil-boot off`, which needs neither.
- A restart on purpose is forgiven only within 30 seconds of the kernel starting and only when the system shuts down cleanly. Holding the power button counts.
