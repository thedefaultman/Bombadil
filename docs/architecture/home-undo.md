# Undo for your own files

> **Status:** Shipped. `undo` puts back, at once, the files under your home folder that the turn changed, and `redo` takes it back. Not built: the changed files struck through one by one on the line, `/etc` going back without a restart, and restore points of the home folder for turns of a coding session.
> **Code:** `src/bombadil/homefiles.py`, `bin/bombadil-home-files`, `src/bombadil/homeundo.py`, `src/bombadil/launcher.py`, `src/bombadil/agentd.py`, `src/bombadil/snapshots.py`, `src/bombadil/brain/service.py`, `src/bombadil/narrate.py`, `src/bombadil/mcp_server.py`, `bin/bombadil`, `shell/PillState.qml`, `shell/StatusLine.qml`, `packaging/bombadil/root/usr/bin/bombadil-install`, `packaging/bombadil/root/usr/share/bombadil/migrate/004-home-restore-points.sh`, `packaging/bombadil/root/usr/bin/bombadil-rollback`, `packaging/bombadil/root/usr/bin/bombadil-smoke`, `tests/test_homefiles.py`, `tests/test_homefiles_btrfs.py`, `tests/test_homeundo.py`
> **Design:** [UX brief, "What does undo cover"](../design/ux-brief.md#decisions-i-picked-a-default-for), [UX brief, live undo that covers your home folder](../design/ux-brief.md#when-it-goes-wrong), [Everyday work brief, home restore points](../design/everyday-work-brief.md#after-these-in-order), [Installed OS brief, rule 1](../design/installed-os-brief.md#the-rules)
> **Verified:** 2026-12-25 on the branch that adds it: the tests in [Tests](#tests), a run of whole turns, `undo` and `redo` through `agentd`, snapper and the helper on a real btrfs home, and the installer's snapper settings read back. No VM was booted. On 2026-12-25 what turns that run together share, and what `undo` and `redo` say then, was added from `agentd.py`, `launcher.py` and `tests/test_agentd_tasks.py`, which was run.

`undo` first took back only the system: a root restore point, applied at the next restart, and nothing under the home folder, which is where your work is. Now every turn also has two restore points of `/home`, one before and one after, and `undo` puts back the files that pair shows the turn changed. Turns that [ran together](../design/several-tasks.md#restore-points-and-undo) share one pair, so `undo` takes their files back together. The system restore point, and everything about it, is in [restore points](restore-points.md).

The rule that shapes all of it: **putting back never loses anything newer, and never deletes a file.** A file goes back only while it is still exactly as the turn left it. Anything changed since, by you, an app or a later turn, stays as it is and the line names it. What is overwritten is by that rule the same as what the "after" restore point holds, so `redo` can copy it back. What the turn made is moved into your Trash, not removed.

## What you see

| You do | The line says |
|---|---|
| `undo` after a turn that changed `notes.md` | `Undone: notes.md is as it was before “tidy my notes”. System files follow when you restart.` with a **Redo** button |
| the turn also made `summary.md` | `Undone: notes.md is as it was before “…”, and summary.md, which it made, is in the Trash.` |
| the same, with several files | `Undone: Documents/plan.txt, a.txt, b.txt and 4 more are as they were before “…”.` (three names, then a count) |
| you edited one of them after the turn | `… Left draft.txt alone: changed since.` |
| you were writing one of them while the turn ran | `… Left draft.txt alone: you or an app wrote it meanwhile.` |
| the turn removed a file you wrote while it ran | `… Left draft.txt alone: you or an app wrote it meanwhile, and it is gone now.` |
| a program still has one open for writing | `… Close the program and say undo again for the rest. Left books.db alone: a program has it open.` |
| `undo` again while the program still has it, with nothing else to put back | `Nothing of “…” was put back; say undo again to go further back. Left books.db alone: a program has it open.` |
| a program holds everything a turn since that undo changed, the first time | `Nothing of “…” was put back; close the program and say undo again.` |
| you put files in a folder the turn made | `… Left project alone: it holds other files now.` |
| the turn renamed or moved a folder | it is renamed back, with everything in it: `Documents/ledger is as it was before “…”.` |
| the turn moved a key, a sign-in or an app's data somewhere else, and nothing renames it back | `… Left Documents/key alone: it was moved from a place undo does not change.` |
| a folder the turn made holds an app's data or a database that is older than the turn, and cannot be renamed back | `… Left Apps/tasks alone: it holds data undo does not move.` |
| you committed in a git repository the turn made | `… Left project/.git alone: it is a git repository with newer changes.` |
| several of them for one reason | one sentence for each reason, in the plural (`Left a.txt and b.txt alone: …`) |
| the turn changed no file of yours that can be put back | `Undone. System files go back to before “…” when you restart. No file of yours needed putting back; projects and apps’ data are never put back.` |
| there are no restore points of home (a coding session's turn, or a turn before this was installed) | the older line: `… Your home folder and apps stay as they are.` |
| putting back failed | `… Your files were not put back: <reason>. Say undo to try again.` The system undo still happens |
| putting back one turn failed, while a restart is pending | `Nothing of “…” was put back; say undo to try again.` |
| putting back did not finish (the helper failed, or took too long and goes on) | `… Not all of your files were put back: <reason>.` A later step back says `Putting back the files of “…” did not finish; say undo to try again.` `redo` takes back what did go |
| `undo` again after one that was cut off, when there is nothing more it can put back | `The files of “…” are as they were before it: the undo that was cut off got that far.`, or, when something had to be left, `The undo of “…” that was cut off had got as far as it could.` and the reasons. It goes no further back, so that `redo` is still about that turn |
| `undo` again after one that was cut off, while a program holds a file | `Putting back the files of “…” is not finished; close the program and say undo again.` |
| `undo` passes a turn that never ended (no restore point of home after it) | `… What “…” changed in your files stays: no restore point was taken when it ended.` (`Part of what “…” changed …` when some of it did go back) |
| the second restore point of home could not be taken | as an error on the line: `your files cannot be put back after this turn: snapper failed (…). Restore point <n> of your home folder still has them as they were before it.` |
| `redo` before you restart | `Redone: notes.md is as “tidy my notes” left it. Nothing changes at restart now.` |
| `redo` after you restarted | `Redone: notes.md is as “…” left it. The system stays as the undo left it.` |
| `redo` failed | `Could not redo your files; say redo to try again.` The record stays |
| `redo` after you restarted, when you changed every file since | `Nothing was redone. The system stays as the undo left it. Left a.txt alone: changed since.` |
| `redo` of the second of two undos | `… The system still goes back to before “…” when you restart.` |
| `redo` again after a `redo` that was cut off | what is left is put back, and the line still says `Nothing changes at restart now.` |
| `redo` after an undo stopped something on the Autopilot list | `… Still gone from Autopilot: <titles>. Ask again to set it up.` |
| `redo` while turns are running | `Redo waits until this turn ends (or say stop).`, or, with more than one, `Redo waits until the running tasks end (or say stop).` Nothing is stopped |
| `redo` with nothing to take back | `Nothing to redo.` |
| `undo` right after a `note:` line, or `redo` right after that note was taken back | the note and nothing else is taken back or written again: `Took it out of today's notes.`, `Noted in today's notes again.` ([notes](notes.md#undo)) |
| undo asked of the agent, when no restore point can be taken after putting back | `… What this turn changes from here on cannot be undone: no restore point could be taken.` |
| `undo` while tasks that share the restore points still run, and more than one has been in them | `“tidy my notes” and “…” are still working. Undo stops that and takes back everything done by the tasks that ran together. Say undo again to do it.` (`is still working` when only one is left.) Nothing is stopped until the second `undo` |
| `undo` that takes the system back past turns that ran together | the line also says `The task that ran with it went back too.`, or `The 2 tasks that ran with it went back too.` |
| the agent's `rollback`, or `bombadil undo` in a turn's shell, in a turn that shares its restore points | `This task ran beside others on one restore point, so only your own “undo” can take them back, all of them together.` Nothing changes |
| `bombadil undo` in a terminal, when `agentd` goes away before it answers | on stderr, with exit code 1: `agentd went away before it answered, so what was done is not known. Check before you ask again.` |

While the restart that applies an undo has not happened, turns that run are already covered for the system. Their files are not, so `undo` puts those back, a restore point at a time (turns that ran together go at once): `notes.md is as it was before “…”. Its system changes go when you restart, with the rest.` The same after the restart, without the second sentence, for the turns that ran in between. A turn whose files could not be put back is not skipped: `undo` tries it again, and never goes further back past it first. The marker of the last undo holds its number as `owed` until its files are back, so this also covers the turn whose own `undo` failed, was cut off half way, or left a file that a program held open. The same goes for going back to a restore point by number (the `rollback` tool, the update's `Restart and go back`) and for a [way back](recovery.md) after failed starts: they take back the system only, and a later `undo` still reaches the files. Both write a new marker, and it keeps as `filed` the turns whose files an earlier `undo` had put back already (`recovery.put_back_already`), so the next `undo` does not go over them again and report its own work as `changed since`.

The line of an `undo` or a `redo` is never cut short: it may run to many lines, since it names files and reasons.

The words are `redo`, `redo that`, `redo it` and `redo the last change`. The `Redo` button sits on the line of an undo and is there while that line is; a line that changed nothing (`Nothing to undo yet.`) has none. In a terminal, `bombadil undo` and `bombadil redo` do the same: they go through `agentd` when it is running, so what is running is ended first (and `redo` waits for it). Where tasks have run together, the first `undo` only says that they are still working. When you ask the agent in your own words, its `rollback` tool goes the same way, and leaves its own turn alone ([below](#an-undo-asked-of-the-agent)). With a number, it rolls only the system back to that restore point, says so, and ends `redo`.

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

Around every turn that has a system restore point, `agentd` takes a snapper `pre` and `post` of the `home` config (`AgentD._home_before`, `_home_after`). Turns that share that restore point have one pair: the `pre` is taken for the first of them, and the `post` when the last has ended. The `pre` carries `bombadil_root=<the system restore point's number>` in snapper's userdata, which is how `undo` finds it again, and `bombadil_at=<the time>`, to the millisecond. The `post` is taken before the closing line says the turn is over (for turns that share it, the closing line of the last), also when the turn was stopped or fell over. After a Stop it is taken once `procs.Stopper` has ended what the stopped turns started, or after 60 seconds (a `pacman` that is finishing its package can take longer). A shell line (`!…`) and an update are turns like any other.

- The turns of an update share one system restore point, so there can be several pairs for one number. They are put back newest first.
- A pair older than the system restore point it names is from before a reinstall, which starts the numbers again, and is not used.
- A turn without a `post` (the computer lost power during it) has no "after" to compare with, and its files are not put back. An `undo` that passes over such a turn says so.
- The config is made by the installer (`snapper_setup`). It keeps 60 numbered restore points, two for each restore point of the system, so it reaches as far back as the system's 30. An installed computer gets the change from the migrate step `004-home-restore-points.sh`, which leaves a limit you chose yourself.
- A coding session's turn (`bombadil snapshot --hook`) has no pair. Sessions work in `~/Projects`, which restore points of home leave out.

### Putting back

`homefiles.put(want, expect)` runs as root through `sudo bombadil-home-files`, because snapper keeps `/home/.snapshots` for root. `want` is the `pre`, `expect` is the `post`.

1. It walks both restore points and lists what differs: kind, owner, permissions, contents, and a link's target. Times and extended attributes alone are not a change. A file untouched between the two has the same inode number and times, so its contents are not read.
2. A folder the turn moved is renamed back first. btrfs gives a folder the same inode number in every restore point and through a rename, so a folder that is gone from `post` at one path and new at another, with one number, is the same folder. It is renamed only when it still is the live one, nothing is at the old path now, and neither path was written by you during the turn. Folders moved inside moved folders are renamed outermost first. A second go finds a folder that was renamed back already and carries on. Everything in it goes along, what undo does not compare (an app's data, hidden databases) and what you added since included; the files the turn changed inside it are then put back one by one. A folder the turn had moved to the Trash comes back out, and the Trash's record of it goes.
3. For each difference, it looks at the file as it is now:
   - already as `want` has it: nothing to do;
   - named by the Brain or by `agentd` as written by you or an app while the turn ran, under its old name or the one the turn gave it: left;
   - not as `expect` has it: left, "changed since";
   - open for writing by some program (seen in `/proc`): left, "a program has it open", since what it writes next would go to the replaced copy;
   - otherwise planned.
4. What the turn made goes first. A folder Bombadil itself puts things in stays, even when the turn made it: `~/.config` and `~/.bombadil`, and `~/.config/systemd` with its `user` and `*.wants` folders. The first promise, watcher or thing learned makes them, and what `agentd` put there during the turn is not the turn's. The turn's own files in them still go. Any other folder the turn made, still exactly as it left it, goes into the Trash in one piece, unless it holds an app's data or a database from before the turn (one moved in that could not be renamed back), or a key, a sign-in or other thing undo never takes back: then all of it stays. Those are told by their inode numbers, which a move keeps: what `want` has in the places undo never takes back, two folders down, is not taken away where it turns up. Other files and links go one by one, deepest first, and a folder is removed only once it is empty. The Trash is the usual one (`~/.local/share/Trash`, with a `.trashinfo` that records where the file was), so a file manager can put anything back. A name the Trash had before the turn is not used again, so what the turn emptied can come back under its own.
5. Then databases, and then creations, parents first. Where one kind of thing replaces another (a folder where a file was), the copy is made before the other is taken away, so a full disk leaves what was there. A new copy is made beside the file (a btrfs reflink, so it costs no space), given the old owner and permissions and whatever extended attributes (tags, comments) the file got since the turn, checked once more against `expect`, and renamed into place. A file that did not exist is linked in, never over one made in the meantime.

One `put` runs at a time (a lock on `/home`). The helper carries on if the `agentd` that asked for it dies, and a `redo` or `undo` asked of the new one waits for it.

Every path is walked one folder at a time without following symlinks, in the live home and in both restore points. A folder that is a subvolume or a mount of its own is never entered or removed. An error that is not "it is not there" (too many open files, a failing disk) stops the run or is reported for that one path, never taken as a missing folder, and the report still says what was done.

Some things stay together or stay put:

- A database and its write-ahead log (`-wal`) or journal (`-journal`) go back together or not at all, also when only one of them was written by someone else. They are changed as one step: every copy is made before anything moves, and a step that fails takes back the ones before it.
- SQLite's shared memory (`-shm`) is never written: it is made again from the log, and an old one beside a newer log is wrong. (`redo` restores a whole folder's, from the same moment as the rest.)
- The Trash is only ever added to or restored from. What the turn put there stays there when the file comes back, a database and its log included.
- A git repository is told by what is in it (`HEAD` with `objects/` and `refs/`, or with `commondir`), so `.git`, a bare repository, a submodule's and a worktree's count alike. In one that existed before the turn, nothing under `objects/` or `lfs/` is taken away: a branch made since may need it, and unused objects do no harm. Inside a repository nothing counts as a cache, since a branch or a stash can be called anything; only lock files are left. A repository the turn made goes to the Trash as a whole folder, and if anything in it is newer (you committed, or wrote in it), all of it stays. A worktree the turn added goes with its own folder in the repository, or both stay.

### What is never put back

| Left alone | Why |
|---|---|
| `~/.cache`, hidden caches, logs, lock files, and databases inside hidden folders (inside a git repository, only its lock files) | programs rebuild them or own them |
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

The `post` holds whatever happened during the turn, yours included. The [Brain](brain.md) knows who wrote what (by the cgroup of the writer), so `homeundo` asks it (`written`, a time window from the moment of the `pre`, `bombadil_at`, to a few seconds after the `post`, but never past an `undo` or `redo` that ran since, which `undo-runs.json` notes) for what was not the turn's own work then, and leaves those: what `you`, a coding session or an app wrote, moved or removed; what was saved in a window or an app that a turn opened (the terminal, the browser, Files, an app of yours), which stays in that turn's cgroup; and what something an earlier turn left running wrote. What the helper itself writes back counts as nobody's save, and what a job or a timer the turn started writes (their units are outside the turn's scope) counts as the turn's. Without the Brain nothing is named, and a file is still only put back while it is as the turn left it.

A file of yours that the turn renamed stays under its new name, with what you wrote in it: it is the same file (btrfs gives it the same number), so it is not taken for something the turn made and put in the Trash.

What `agentd` itself writes for you outside any turn is one thing it does not need the Brain for: a `note:` line, and taking one back or writing it again, are each recorded (`homeundo.own_write`), and undo names them with the Brain or without it, so a note written while a turn ran stays.

The Brain writes those down (the `written` table of `brain.db`) before it decides what is a thing, so settings, `.env`, git-ignored files and temporary names count too, and a save of a database's `-wal` or journal names the database as well. The record holds about 100,000 rows (`WRITTEN_KEEP`) and 30 days (`WRITTEN_KEEP_S`). The answer also says whether the time was `covered`: it was not when the Brain or the watcher was not watching for all of it (the Brain writes down the stretches it watched, so a restart in between does not lose them), events were lost, the Brain was still reading about it, or the record no longer goes back that far. An `undo` of a turn that was not covered still puts files back, and its line says so: `The Brain did not see everything written during that turn, so something you saved then may have gone back too; redo brings it back.`

What can still be missed, and so put back over:

- The watcher sends no save, create or delete under `.cache/` and `.local/share/Trash/expunged/` at the top of a home, or under `.git/objects/`, `node_modules/` and `__pycache__/` anywhere (a rename is still sent).
- A file that a program holds open is heard of only when it is closed, and a change of permissions alone is not heard of.

A program other than a window or an app that a turn starts (an editor run from its shell) counts as the turn. The other way round, a change the turn makes through a program that was already running, such as a settings daemon, counts as that program's write and stays. So does a file the browser saves while Bombadil clicks in it ([browser hands](browser-hands.md)): undoing that turn leaves it.

### Redo

One level. `undo` writes `redo.json` as soon as the system part is done, and again when the files are: what it moved (and from which pair), what the undo marker was, and the name under which the rollback kept the running root. `redo`:

- puts the moved files back as the `post` has them, only where each is still as the `undo` left it, and takes away (to the Trash) what `undo` had restored;
- before the restart, also cancels the waiting system rollback (`bombadil-rollback undone <name>` puts that root back), so nothing changes at restart. After two undos, it cancels the second and the system still goes back to before the first;
- after the restart, leaves the system alone, since going back again would discard whatever ran since; the next `undo` then takes back the files again, and only the files;
- keeps the record when putting files back went wrong or a program held one open, so that saying `redo` again tries what is left. A second go at the same turn adds to the record, so `redo` still takes back all of it.

A new turn ends `redo`, except while an `undo` still waits for its restart: every step is content-checked, so a late `redo` there cannot overwrite newer work. A `redo` while a turn runs waits for it rather than stopping it. A `redo` typed right after an `undo` took back a note writes the note again and does none of this ([notes](notes.md#undo)).

**An undo that is cut off.** Putting back takes a while, and it can stop part way: `agentd` dies or is restarted, the power goes, or you press Stop while the agent is undoing. So before the helper touches a file, `redo.json` names the restore points it is about to put back (`cut`, one `[pre, post]` for each pair). The record from the finished run replaces that with what moved. If there is no finished run, `redo` asks for everything that differs between the two restore points of each pair, oldest first (`bombadil-home-files changes`), but what you or an app wrote while the turn ran. A file the `undo` never reached is as `post` has it and is passed over, one it put back is as `pre` has it and is copied back, and one you changed since is left and named. A run that failed but had moved nothing leaves the record of the `undo` before as it was. A helper that took longer than `agentd` waits (900 seconds) goes on, so its pairs stay in `cut`.

A folder the turn made goes to the Trash in one piece, app data and `node_modules` with it, so for a `cut` pair `redo` also asks for what such a folder held (`changes --whole`).

**A redo that is cut off** has often called off the rollback already, so it writes that down at once (`cancelled`), and the next `redo` puts back the rest and still says that nothing changes at restart. The undo marker is told before `redo` moves a file: after a restart that the files are to be taken back again (`owed`), and after a way back that the turn is no longer `filed`. A `redo` that brings nothing back writes the marker as it was, so `undo` stays where it was. When the helper fails, whether anything came back is read from the files themselves (which file is at each path asked for, and when it last changed), and a helper that took longer than `agentd` waits counts as yes, because it goes on.

`redo.json` and `undo.json` are written beside and renamed into place, so a computer that stops meanwhile leaves the old one whole.

### An undo asked of the agent

"Undo that and write it again" runs in a turn of its own. When that turn shares its restore points with others, `rollback` refuses, as above. Otherwise the turn's `rollback` leaves that turn's own restore point alone, and takes a restore point of home right after putting files back (userdata `bombadil_mid=<the turn's system restore point>`). `HomeUndo.pairs` then counts that turn from the mark, not from its start, so a later `undo` takes back only what the turn did after undoing, and never re-does the undo. The marker lists such turns in `asked`. If the turn did nothing more, the next `undo` simply goes a turn further back. Codex is told to wait 1200 s for a tool (`providers.TOOL_TIMEOUT_SEC`), longer than the helper may take, so a slow undo is not read as failed and asked for again.

### Units and autopilot

When restored files include units under `~/.config/systemd/user`, `systemd --user` is told (`daemon-reload`), and a unit whose file went is stopped first. Promises, watchers and routines that the undone turns made are stopped by [autopilot](autopilot.md), not by copying files; `redo` does not bring them back.

### Deletions and "can't be undone"

`rm` under home used to be marked irreversible. When a turn has restore points of home, the narrator marks it only if undo cannot bring it back (`narrate._undo_brings_back`): the home folder itself or a pattern over all of it, `~/Projects`, anything never put back (above), deleting a whole hidden folder or an app's folder, and any path it cannot read for certain (a variable, a substitution). It follows the shell's folder through `cd`, `pushd` and `popd`, subshells and `bash -c`, across the commands of one turn (`narrate.Cwd`), and looks through symlinks (`realpath`) and onto other volumes (also a mount inside the folder being deleted, or a subvolume one step down), so a delete that lands somewhere undo does not reach is marked. It does not see everything a command can do (`xargs rm`, a `python -c` script, a symlink made earlier in the same command); what it misses is still put back when it is under home. Codex starts each command in a folder its stream does not name, so in a Codex turn a relative name is read as anywhere and deleting it is marked, and a file its patch deletes is judged as `rm` of it (`narrate.file_change_step`).

### A turn that changed nothing

A turn the account's limit stopped at once leaves an empty restore point, which `undo` must step past (unless a task that shares it changed something). It is not empty when its pairs of home differ in something other than what you or `agentd` saved meanwhile, such as a note (`HomeUndo.changed`, `bombadil-home-files changes`): a script can write files that the narrator saw no step of.

## Interfaces other pieces depend on

| Name | What |
|---|---|
| `bombadil-home-files changes PRE POST [--whole]` | JSON: each path from `/home` that differs, with `state` `restorable`, `back` or `changed`. `--whole` adds everything in a folder made between the two that is not there now, what is not compared too |
| `bombadil-home-files put WANT EXPECT` | standard input `{"paths": [...], "leave": [...], "since": <when the turn began>, "redo": true}` (all optional; a `leave` entry ending in `/` is a folder with all in it; `redo` says `paths` are what an undo moved, so what undo does not compare comes back with them); JSON report `written`, `removed`, `trashed` (those in `removed` that are in the Trash), `files` (what to tell of), `left` (path: why), `failed` (path: error) |
| `bombadil-rollback [--device DEV] undone [NAME]` | puts back the root a rollback kept as `NAME` (`@.undone-…`), else the newest |
| `HomeUndo.before/after/mark/put_back/redo/changed` | the restore points round a turn and putting back; `put_back` and `redo` never raise. `put_back(root, starting=…)` tells `starting` the pairs it is about to put back before it touches a file; `redo(record, cut=…)` also asks for everything that differs between each `[pre, post]` of `cut` |
| `recovery.put_back_already(marker, number)` | the turns from restore point `number` on whose files the undo of `marker` has put back: what a marker that replaces it keeps as `filed` |
| `Launcher(files=HomeUndo())` | without `files`, the launcher undoes the system only |
| `Launcher.undone_turns()`, `redone_turns()` | `[(turn number, when)]` of the last undo and redo |
| `local` event of an undo | `redo: true` when it can be taken back |
| brain `written` `{since, until}` | `{"paths": [...], "covered": bool}`; a moved or removed folder ends in `/`; `covered` is false when the Brain cannot vouch for the whole time |
| `homeundo.own_write(path)` | `agentd` says it wrote `path` for the person, itself (a note): undo leaves it if that was while a turn ran |

## State

| File | What |
|---|---|
| `/home/.snapshots/<n>/snapshot` | the restore points, `pre` and `post` |
| `~/.local/state/bombadil/redo.json` | `snapshot`, `system`, `marker`, `what`, `turns`, `files` (groups of `want`, `expect`, `paths`), `points` (the restore points of the turn), `cut` (the `[pre, post]` of a putting back that did not finish), `cancelled` (a `redo` called off the rollback), `aside` (the root the rollback kept), `gone` (Autopilot items it stopped), `also` (later turns that the same restart takes back, so that `redo` brings back what they had learned), `t` |
| `~/.local/state/bombadil/undo.json` | the undo marker, with `covered` (turns up to here the restart takes back), `filed` (turns since whose files went back), `asked` (turns that only undid something so far), `owed` (a turn whose system is taken back and whose files are not yet, or not all) and `held` (a turn whose files a program held, tried once more) |
| `~/.local/state/bombadil/undo-runs.json` | when the last 50 `undo`s and `redo`s ran, so that what they wrote is not read as your own saves |
| `~/.local/state/bombadil/own-writes.json` | when and where `agentd` last wrote 500 notes (or took one back), so that a note written while a turn ran is left |
| `~/.local/share/Trash` | where what a turn made goes, as the freedesktop.org Trash specification says |

## Tests

| What is checked | Where |
|---|---|
| What goes back, what is left, type changes, folders and renames, links, permissions, attributes, redo, exclusions, what was moved out of a place undo leaves alone, symlink traps, databases as one step, app data, the Trash, git repositories, stashes and worktrees, files a program has open, a copy that cannot be made, a second go after a run that stopped, running out of file descriptors, the command line | `tests/test_homefiles.py` |
| The same on a real btrfs home: snapshots, placeholders of subvolumes, reflinks, volumes made or swapped in, renames by inode number | `tests/test_homefiles_btrfs.py` (set `BOMBADIL_BTRFS_DIR`; see its header) |
| The pairs and marks, the helper calls, the Brain's answer, the launcher's words and sentences, redo and its failures, turns since an undo, retries, going back by number, an undo asked of the agent, what `agentd` wrote itself during a turn | `tests/test_homeundo.py` |
| An `undo`, a later step back and a `redo` that are cut off or fail part way, then `redo`; `undo` again after one; the marker after a way back and after going back by number; a turn that never ended; one `put` at a time. The real launcher, `homeundo` and helper, over copies of a folder | `tests/test_undo_cut_off.py` |
| Saves in a window or app a turn opened are not the turn's, a job's are, and the helper's are nobody's | `tests/test_brain_service.py`: `test_written_names_what_you_save_in_a_window_or_app_a_turn_opened`, `test_written_leaves_out_what_a_job_the_turn_started_writes`; `tests/test_brain_core.py`: `test_what_undo_puts_back_is_nobodys_save` |
| `bombadil undo` in a terminal goes through `agentd`, and fails out loud when `agentd` goes away | `tests/test_bombadil_ask.py`: `test_undo_in_a_terminal_goes_through_agentd_when_it_is_there`, `test_an_undo_agentd_never_answered_does_not_look_done` |
| The rollback script keeps what it replaced under a name, and puts that back | `tests/test_installer.py`: `test_redo_can_name_the_root_it_puts_back` |
| Turns that run together have one pair, the closing line speaks for all of them, and the first `undo` while they run only says so | `tests/test_agentd_tasks.py`: `test_tasks_that_ran_together_share_one_restore_point_and_the_last_line_speaks_for_all`, `test_undo_while_two_run_is_said_once_before_it_stops_them` |
| `agentd` takes a `pre` and a `post` round every turn, after a Stop has ended its processes, and `undo` and `redo` reach the files; `redo` never stops a turn | `tests/test_agentd.py`: `test_every_turn_gets_a_restore_point_of_home_before_and_after_and_undo_puts_the_files_back`, `test_a_stopped_turn_still_gets_its_second_restore_point_of_home`, `test_the_second_restore_point_waits_for_what_stop_is_still_ending`, `test_redo_waits_for_a_running_turn_and_never_stops_it`; `tests/test_codex.py`: `test_a_turn_ended_for_the_network_takes_the_second_restore_point_after_its_processes` |
| The Redo button, and a long line in full | `tests/test_pill_qml.py`: `test_an_undo_that_can_be_taken_back_has_a_redo_button`, `test_what_undo_says_is_never_cut_short` |
| Which deletions count as irreversible | `tests/test_narrate.py`: `test_with_restore_points_of_home_only_what_undo_cannot_bring_back_is_irreversible`, `test_a_patch_that_deletes_what_undo_never_puts_back_is_irreversible`; `tests/test_codex.py`: `test_what_codex_deletes_by_a_name_of_its_folder_is_not_taken_to_come_back` |
| An installed VM, with a turn through `agentd`: its edits, removals, new files and a renamed folder go back with `undo`, what the person changed since stays, `redo` puts the turn back, and both hold across the restart that takes the system back | the `undo` smoke ([VM testing](../contributing/vm-testing.md)) |

## Extending

- **Leave another folder alone:** add it to `SKIP_TREES` or `SKIP_FILES` in `homefiles.py`, with the reason in this page's table, and a path in `test_what_undo_never_touches`. If it must not take disk space in restore points either, make it a subvolume in the installer (`HOME_SUBVOLS`).
- **Keep the rule.** Anything new that writes into the home during undo must compare with the `post` state first, and must be something `redo` can copy back. Anything that takes a file away moves it to the Trash.
- **Keep the line honest.** Whatever was not put back is said, with why.

## Known gaps

- `redo` is one level, and only for the last `undo`.
- Two terminals that ask for `undo` at the same moment: the second may print the first one's line. Both are done.
- Coding sessions' turns have no restore points of home.
- A restart of `agentd` while turns run forgets the `pre` it took for them, so no `post` follows and `undo` cannot put their files back. With tasks that run together that can be the work of several asks ([several tasks at once](../design/several-tasks.md#gaps-worth-thinking-about)).
- A file deleted by a turn stays in the restore points until they are pruned, so it still takes disk space for up to about 30 turns.
- A version that `undo` replaced is kept in the restore point after the turn, so `redo` and the restore points reach it only for as long as they are kept (about 30 turns).
- What `undo` moved to the Trash takes disk space until you empty it.
- A change of extended attributes or times alone is not put back.
- A folder the turn moved is renamed back only when it kept its number (a move within the home's volume) and nothing took its old place. Otherwise its files are put back one by one, and a folder that holds older data stays.
- A move out of `~/Projects`, or out of any other subvolume of the home, gives the files new numbers, so they count as made by the turn: `undo` puts them in the Trash, where they can be taken back out, and the subvolume they left does not get them back.
- What was moved out of a place undo never takes back is told by its number two folders down there. Something moved from deeper still goes to the Trash, where it can be taken back out.
- A later step back that fails or is cut off before it moves anything still counts as the last `undo`: `redo` then says that turn stays, and the `undo` before it is no longer redone (its files are in the restore points).
- After an `undo` that was cut off, `redo` asks for every file that differs between the two restore points, so it may name as `changed since` a file that the `undo` never reached and you changed afterwards (it leaves it alone), and it may bring back a file the turn made that you deleted after the turn.
- A subvolume or mount more than one step inside a deleted folder is not looked for when deciding whether to warn.
- A change a turn makes through a program that was already running (a settings daemon) counts as that program's write and stays.
- The warning before a destructive command reads the command, and misses some ([above](#deletions-and-cant-be-undone)).
- The open-file check is made before anything is written: a program that opens a file in the moment between writes to the replaced copy from then on.
- A change made after the turn is missed only when it leaves the file's size, inode number and both times as the turn left them, which takes the clock being set back.
- Changes to apps built in the turn are put back as files; the app reloads them like any edit.
- The system still goes back only at the next restart, also for changes under `/etc` alone (the design has them apply at once).
