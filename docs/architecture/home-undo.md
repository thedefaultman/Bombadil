# Undo for your own files

> **Status:** Shipped. `undo` puts back, at once, the files under your home folder that the turn changed, and `redo` takes it back. Not built: the changed files struck through one by one on the line, `/etc` going back without a restart, and restore points of the home folder for turns of a coding session.
> **Code:** `src/bombadil/homefiles.py`, `bin/bombadil-home-files`, `src/bombadil/homeundo.py`, `src/bombadil/launcher.py`, `src/bombadil/agentd.py`, `src/bombadil/snapshots.py`, `src/bombadil/brain/service.py`, `src/bombadil/narrate.py`, `src/bombadil/mcp_server.py`, `bin/bombadil`, `shell/PillState.qml`, `shell/StatusLine.qml`, `packaging/bombadil/root/usr/bin/bombadil-install`, `packaging/bombadil/root/usr/share/bombadil/migrate/004-home-restore-points.sh`, `packaging/bombadil/root/usr/bin/bombadil-rollback`, `packaging/bombadil/root/usr/bin/bombadil-smoke`, `tests/test_homefiles.py`, `tests/test_homefiles_btrfs.py`, `tests/test_homeundo.py`
> **Design:** [UX brief, "What does undo cover"](../design/ux-brief.md#decisions-i-picked-a-default-for), [UX brief, live undo that covers your home folder](../design/ux-brief.md#when-it-goes-wrong), [Everyday work brief, home restore points](../design/everyday-work-brief.md#after-these-in-order), [Installed OS brief, rule 1](../design/installed-os-brief.md#the-rules)
> **Verified:** 2026-12-25 on the branch that adds it: the tests in [Tests](#tests), a run of whole turns, `undo` and `redo` through `agentd`, snapper and the helper on a real btrfs home, and the installer's snapper settings read back. No VM was booted.

`undo` first took back only the system: a root restore point, applied at the next restart, and nothing under the home folder, which is where your work is. Now every turn also has two restore points of `/home`, one before and one after, and `undo` puts back the files that pair shows the turn changed. The system restore point, and everything about it, is in [restore points](restore-points.md).

The rule that shapes all of it: **putting back never loses anything newer, and never deletes a file.** A file goes back only while it is still exactly as the turn left it. Anything changed since, by you, an app or a later turn, stays as it is and the line names it. What is overwritten is by that rule the same as what the "after" restore point holds, so `redo` can copy it back. What the turn made is moved into your Trash, not removed.

## What you see

| You do | The line says |
|---|---|
| `undo` after a turn that changed `notes.md` | `Undone: notes.md is as it was before “tidy my notes”. System files follow when you restart.` with a **Redo** button |
| the turn also made `summary.md` | `Undone: notes.md is as it was before “…”, and summary.md, which it made, is in the Trash.` |
| the same, with several files | `Undone: Documents/plan.txt, a.txt, b.txt and 4 more are as they were before “…”.` (three names, then a count) |
| you edited one of them after the turn | `… Left draft.txt alone: changed since.` |
| you were writing one of them while the turn ran | `… Left draft.txt alone: you or an app wrote it meanwhile.` |
| a program still has one open for writing | `… Left books.db alone: a program has it open.` (close it, then `redo` and `undo` again) |
| you put files in a folder the turn made | `… Left project alone: it holds other files now.` |
| several of them for one reason | one sentence for each reason, in the plural (`Left a.txt and b.txt alone: …`) |
| the turn changed no file of yours that can be put back | `Undone. System files go back to before “…” when you restart. No file of yours needed putting back; projects and apps’ data are never put back.` |
| there are no restore points of home (a coding session's turn, or a turn before this was installed) | the older line: `… Your home folder and apps stay as they are.` |
| putting back failed | `… Your files were not put back: <reason>.` The system undo still happens |
| putting back one turn failed, while a restart is pending | `Nothing of “…” was put back; say undo to try again.` |
| `redo` before you restart | `Redone: notes.md is as “tidy my notes” left it. Nothing changes at restart now.` |
| `redo` after you restarted | `Redone: notes.md is as “…” left it. The system stays as the undo left it.` |
| `redo` failed | `Could not redo your files; say redo to try again.` The record stays |
| `redo` of the second of two undos | `… The system still goes back to before “…” when you restart.` |
| `redo` after an undo stopped something on the Autopilot list | `… Still gone from Autopilot: <titles>. Ask again to set it up.` |
| `redo` while a turn is running | `Redo waits until this turn ends (or say stop).` The turn is not stopped |
| `redo` with nothing to take back | `Nothing to redo.` |

While the restart that applies an undo has not happened, turns that run are already covered for the system. Their files are not, so `undo` puts those back, a turn at a time: `notes.md is as it was before “…”. Its system changes go when you restart, with the rest.` The same after the restart, without the second sentence, for the turns that ran in between. A turn whose files could not be put back is not skipped: `undo` tries it again, and never goes further back past it first.

The line of an `undo` or a `redo` is never cut short: it may run to many lines, since it names files and reasons.

The words are `redo`, `redo that`, `redo it` and `redo the last change`. The `Redo` button sits on the line of an undo and is there while that line is. In a terminal, `bombadil undo` and `bombadil redo` do the same. When you ask the agent in your own words, its `rollback` tool goes the same way, and leaves its own turn alone ([below](#an-undo-asked-of-the-agent)). With a number, it rolls only the system back to that restore point, says so, and ends `redo`.

## How it works

```mermaid
sequenceDiagram
    actor P as Person
    participant A as agentd
    participant R as snapper root
    participant H as snapper home
    participant T as the turn
    participant F as bombadil-home-files (root)
    P->>A: ask
    A->>R: create turn:12, restore point 40
    A->>H: create --type pre, userdata bombadil_root=40
    A->>T: run
    T-->>A: changes to / and to your files
    A->>H: create --type post --pre-number N
    A-->>P: closing line with Undo
    P->>A: undo
    A->>R: list, then bombadil-rollback 40 (system, next boot)
    A->>H: list, find the pre and post with bombadil_root=40
    A->>F: put WANT=pre EXPECT=post, leave what you wrote
    F-->>A: written, removed, left, failed
    A-->>P: Undone, what it put back and what it left, with Redo
```

### The two restore points

Around every turn that has a system restore point, `agentd` takes a snapper `pre` and `post` of the `home` config (`AgentD._home_before`, `_home_after`). The `pre` carries `bombadil_root=<the system restore point's number>` in snapper's userdata, which is how `undo` finds it again. The `post` is taken before the closing line says the turn is over, also when the turn was stopped or fell over. A shell line (`!…`) and an update are turns like any other.

- The turns of an update share one system restore point, so there can be several pairs for one number. They are put back newest first.
- A pair older than the system restore point it names is from before a reinstall, which starts the numbers again, and is not used.
- A turn without a `post` (the computer lost power during it) has no "after" to compare with, and its files are not put back.
- The config is made by the installer (`snapper_setup`). It keeps 60 numbered restore points, two a turn, so 30 turns like the system's. An installed computer gets the change from the migrate step `004-home-restore-points.sh`, which leaves a limit you chose yourself.
- A coding session's turn (`bombadil snapshot --hook`) has no pair. Sessions work in `~/Projects`, which restore points of home leave out.

### Putting back

`homefiles.put(want, expect)` runs as root through `sudo bombadil-home-files`, because snapper keeps `/home/.snapshots` for root. `want` is the `pre`, `expect` is the `post`.

1. It walks both restore points and lists what differs: kind, owner, permissions, contents, and a link's target. Times and extended attributes alone are not a change. A file untouched between the two has the same inode number and times, so its contents are not read.
2. For each, it looks at the file as it is now:
   - already as `want` has it: nothing to do;
   - named by the Brain as written by you or an app while the turn ran: left;
   - not as `expect` has it: left, "changed since";
   - open for writing by some program (seen in `/proc`): left, "a program has it open", since what it writes next would go to the replaced copy;
   - otherwise planned.
3. What the turn made goes first. A folder it made, still exactly as it left it, goes into the Trash in one piece. Other files and links go one by one, deepest first, and a folder is removed only once it is empty. The Trash is the usual one (`~/.local/share/Trash`, with a `.trashinfo` that records where the file was), so a file manager can put anything back.
4. Then creations, parents first: a new copy is made beside the file (a btrfs reflink, so it costs no space), given the old owner and permissions, checked once more against `expect`, and renamed into place. A file that did not exist is linked in, never over one made in the meantime.

Every path is walked one folder at a time without following symlinks, in the live home and in both restore points. A folder that is a subvolume or a mount of its own is never entered or removed. An error that is not "it is not there" (too many open files, a failing disk) stops the run or is reported for that one path, never taken as a missing folder, and the report still says what was done.

Some things stay together or stay put:

- A database and its write-ahead log (`-wal`) or journal (`-journal`) go back together or not at all, also when only one of them was written by someone else.
- SQLite's shared memory (`-shm`) is never written: it is made again from the log, and an old one beside a newer log is wrong.
- The Trash is only ever added to or restored from. What the turn put there stays there when the file comes back.
- The objects of a git repository that existed before the turn are not taken away: a branch made since may need them, and unused ones do no harm. A repository the turn made goes to the Trash whole.

### What is never put back

| Left alone | Why |
|---|---|
| `~/.cache`, hidden caches, logs, lock files, and databases inside hidden folders | programs rebuild them or own them |
| `node_modules`, `__pycache__`, anywhere | the programs that made them make them again, and taking them away one by one would flood the Trash |
| `~/.local/state`, `~/.local/share/bombadil` | Bombadil's own record, mail and browser profile; an undo must not erase what was undone |
| `~/.claude`, `~/.claude.json`, `~/.codex`, `~/.local/share/claude`, keyrings, `~/.gnupg`, `~/.pki` | sign-ins and secrets |
| `~/.config/chromium`, `~/.mozilla`, `~/.thunderbird` | browsing and mail state |
| `~/Projects` | a subvolume of its own, in no restore point; its history is git's |
| `~/Apps/<name>/data` | an app's data is never undone ([UX brief, piece 3](../design/ux-brief.md#3-apps-change-in-front-of-you-and-undo-in-a-second)) |
| `~/.bombadil/memory.md` | what Bombadil learned is taken back line by line |
| `~/.config/systemd/user/…/bombadil-*` | promises and watchers, which `undo` stops itself ([autopilot](autopilot.md)) |
| shell histories and the like | yours, and about you |

Your own documents are not filtered: a database or a `.log` in `~/Documents` goes back like any file. A Trash a turn emptied is restored.

The list is `homefiles.SKIP_TREES`, `SKIP_FILES`, `SKIP_NAMES`, `HIDDEN_DIRS` and `HIDDEN_FILES`, and `homefiles.skipped` is the one question everything asks (the narrator asks it too).

### What you did while the turn ran

The `post` holds whatever happened during the turn, yours included. The [Brain](brain.md) knows who wrote what (by the cgroup of the writer), so `homeundo` asks it (`written`, a time window) for what `you`, a coding session or an app wrote, moved or removed then, and leaves those. Without the Brain nothing is named, and a file is still only put back while it is as the turn left it.

The Brain writes those down (the `written` table of `brain.db`) before it decides what is a thing, so settings, `.env`, git-ignored files and temporary names count too, and a save of a database's `-wal` or journal names the database as well. The record holds about 100,000 rows (`WRITTEN_KEEP`) and 30 days (`WRITTEN_KEEP_S`). The answer also says whether the time was `covered`: it was not when the Brain or the watcher was not watching for all of it (the Brain writes down the stretches it watched, so a restart in between does not lose them), events were lost, the Brain was still reading about it, or the record no longer goes back that far. An `undo` of a turn that was not covered still puts files back, and its line says so: `The Brain did not see everything written during that turn, so something you saved then may have gone back too; redo brings it back.`

What can still be missed, and so put back over:

- The watcher sends no save, create or delete under `.cache/` and `.local/share/Trash/expunged/` at the top of a home, or under `.git/objects/`, `node_modules/` and `__pycache__/` anywhere (a rename is still sent).
- A file that a program holds open is heard of only when it is closed, and a change of permissions alone is not heard of.

The other way round, a change the turn makes through a program that was already running, such as a settings daemon, counts as that program's write and stays.

### Redo

One level. `undo` writes `redo.json` as soon as the system part is done, and again when the files are: what it moved (and from which pair), what the undo marker was, and the name under which the rollback kept the running root. `redo`:

- puts the moved files back as the `post` has them, only where each is still as the `undo` left it, and takes away (to the Trash) what `undo` had restored;
- before the restart, also cancels the waiting system rollback (`bombadil-rollback undone <name>` puts that root back), so nothing changes at restart. After two undos, it cancels the second and the system still goes back to before the first;
- after the restart, leaves the system alone, since going back again would discard whatever ran since;
- keeps the record when putting files back went wrong, so that saying `redo` again tries what is left.

A new turn ends `redo`, except while an `undo` still waits for its restart: every step is content-checked, so a late `redo` there cannot overwrite newer work. A `redo` while a turn runs waits for it rather than stopping it.

### An undo asked of the agent

"Undo that and write it again" runs in a turn of its own. The turn's `rollback` leaves that turn's own restore point alone, and takes a restore point of home right after putting files back (userdata `bombadil_mid=<the turn's system restore point>`). `HomeUndo.pairs` then counts that turn from the mark, not from its start, so a later `undo` takes back only what the turn did after undoing, and never re-does the undo. The marker lists such turns in `asked`. If the turn did nothing more, the next `undo` simply goes a turn further back.

### Units and autopilot

When restored files include units under `~/.config/systemd/user`, `systemd --user` is told (`daemon-reload`), and a unit whose file went is stopped first. Promises, watchers and routines that the undone turns made are stopped by [autopilot](autopilot.md), not by copying files; `redo` does not bring them back.

### Deletions and "can't be undone"

`rm` under home used to be marked irreversible. When a turn has restore points of home, the narrator marks it only if undo cannot bring it back (`narrate._undo_brings_back`): the home folder itself or a pattern over all of it, `~/Projects`, anything never put back (above), deleting a whole hidden folder or an app's folder, and any path it cannot read for certain (a variable, a substitution). It follows the shell's folder through `cd`, `pushd` and `popd`, subshells and `bash -c`, across the commands of one turn (`narrate.Cwd`), and looks through symlinks (`realpath`) and onto other volumes, so a delete that lands somewhere undo does not reach is marked. It does not see everything a command can do (`xargs rm`, a `python -c` script, a symlink made earlier in the same command); what it misses is still put back when it is under home.

### A turn that changed nothing

A turn the account's limit stopped at once leaves an empty restore point, which `undo` must step past. It is not empty when its pairs of home differ (`HomeUndo.changed`, `bombadil-home-files changes`): a script can write files that the narrator saw no step of.

## Interfaces other pieces depend on

| Name | What |
|---|---|
| `bombadil-home-files changes PRE POST` | JSON: each path from `/home` that differs, with `state` `restorable`, `back` or `changed` |
| `bombadil-home-files put WANT EXPECT` | standard input `{"paths": [...], "leave": [...]}` (both optional; a `leave` entry ending in `/` is a folder with all in it); JSON report `written`, `removed`, `trashed` (those in `removed` that are in the Trash), `files` (what to tell of), `left` (path: why), `failed` (path: error) |
| `bombadil-rollback [--device DEV] undone [NAME]` | puts back the root a rollback kept as `NAME` (`@.undone-…`), else the newest |
| `HomeUndo.before/after/mark/put_back/redo/changed` | the restore points round a turn and putting back; `put_back` and `redo` never raise |
| `Launcher(files=HomeUndo())` | without `files`, the launcher undoes the system only |
| `Launcher.undone_turns()`, `redone_turns()` | `[(turn number, when)]` of the last undo and redo |
| `local` event of an undo | `redo: true` when it can be taken back |
| brain `written` `{since, until}` | `{"paths": [...], "covered": bool}`; a moved or removed folder ends in `/`; `covered` is false when the Brain cannot vouch for the whole time |

## State

| File | What |
|---|---|
| `/home/.snapshots/<n>/snapshot` | the restore points, `pre` and `post` |
| `~/.local/state/bombadil/redo.json` | `snapshot`, `system`, `marker`, `what`, `turns`, `files` (groups of `want`, `expect`, `paths`), `aside` (the root the rollback kept), `gone` (Autopilot items it stopped), `t` |
| `~/.local/state/bombadil/undo.json` | the undo marker, with `covered` (turns up to here the restart takes back), `filed` (turns since whose files went back) and `asked` (turns that only undid something so far) |
| `~/.local/share/Trash` | where what a turn made goes, as the freedesktop.org Trash specification says |

## Tests

| What is checked | Where |
|---|---|
| What goes back, what is left, type changes, folders, links, permissions, redo, exclusions, symlink traps, databases, the Trash, git objects, files a program has open, running out of file descriptors, the command line | `tests/test_homefiles.py` |
| The same on a real btrfs home: snapshots, placeholders of subvolumes, reflinks, volumes made or swapped in | `tests/test_homefiles_btrfs.py` (set `BOMBADIL_BTRFS_DIR`; see its header) |
| The pairs and marks, the helper calls, the Brain's answer, the launcher's words and sentences, redo and its failures, turns since an undo, an undo asked of the agent | `tests/test_homeundo.py` |
| The rollback script keeps what it replaced under a name, and puts that back | `tests/test_installer.py`: `test_redo_can_name_the_root_it_puts_back` |
| `agentd` takes a `pre` and a `post` round every turn, and `undo` and `redo` reach the files; `redo` never stops a turn | `tests/test_agentd.py`: `test_every_turn_gets_a_restore_point_of_home_before_and_after_and_undo_puts_the_files_back`, `test_a_stopped_turn_still_gets_its_second_restore_point_of_home`, `test_redo_waits_for_a_running_turn_and_never_stops_it` |
| The Redo button, and a long line in full | `tests/test_pill_qml.py`: `test_an_undo_that_can_be_taken_back_has_a_redo_button`, `test_what_undo_says_is_never_cut_short` |
| Which deletions count as irreversible | `tests/test_narrate.py`: `test_with_restore_points_of_home_only_what_undo_cannot_bring_back_is_irreversible` |
| An installed VM: a home file changed by a turn is back after `bombadil undo` | the `undo` smoke (`undo-put-the-home-file-back`) |

## Extending

- **Leave another folder alone:** add it to `SKIP_TREES` or `SKIP_FILES` in `homefiles.py`, with the reason in this page's table, and a path in `test_what_undo_never_touches`. If it must not take disk space in restore points either, make it a subvolume in the installer (`HOME_SUBVOLS`).
- **Keep the rule.** Anything new that writes into the home during undo must compare with the `post` state first, and must be something `redo` can copy back. Anything that takes a file away moves it to the Trash.
- **Keep the line honest.** Whatever was not put back is said, with why.

## Known gaps

- `redo` is one level, and only for the last `undo`.
- Coding sessions' turns have no restore points of home.
- A file deleted by a turn stays in the restore points until they are pruned, so it still takes disk space for up to about 30 turns.
- A version that `undo` replaced is kept in the restore point after the turn, so `redo` and the restore points reach it only for as long as they are kept (about 30 turns).
- What `undo` moved to the Trash takes disk space until you empty it.
- A change of extended attributes or times alone is not put back.
- A change a turn makes through a program that was already running (a settings daemon) counts as that program's write and stays.
- The warning before a destructive command reads the command, and misses some ([above](#deletions-and-cant-be-undone)).
- The open-file check is made before anything is written: a program that opens a file in the moment between writes to the replaced copy from then on.
- Two writes to one file within the same second of the `post` and the undo cannot be told apart from the turn's own only when the size, inode and both times match, which needs the clock to be set back.
- Changes to apps built in the turn are put back as files; the app reloads them like any edit.
- The system still goes back only at the next restart, also for changes under `/etc` alone (the design has them apply at once).
