# Self-fix

> **Status:** Partly shipped
> **Code:** `src/bombadil/fixes.py`, `bin/bombadil-fixes`, `src/bombadil/faults.py`, `src/bombadil/fix_lines.py`, `src/bombadil/agentd.py` (the `fix` and `fault` messages), `share/skills/bombadil-fix/`, `packaging/bombadil/root/usr/share/libalpm/hooks/90-bombadil-fixes.hook`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-fixes-watch.service`
> **Design:** [Bombadil fixes itself](../design/self-fix-brief.md)
> **Verified:** 2026-12-26 by reading the code and running `tests/test_fixes.py` against a made-up installed tree and a made-up project, after reviewers tried to break it. It has not run on a computer with Bombadil installed, against a real pacman upgrade or a real GitHub account ([known gaps](#known-gaps))

A fault of Bombadil's own used to end with a line that said it failed. Now the agent can read what failed, change
Bombadil's source, test the change, put it into the running system and offer it to the project, all from an ordinary
turn. The parts that could strand a computer or speak for the person are kept out of its reach, and a press stays a
press.

## How it works

```mermaid
flowchart TB
    F["a service that failed:<br/>faults.report"] -->|"fault"| A["agentd (fix_lines):<br/>the line with Fix it"]
    A -->|"press: a turn"| T["the agent, with the<br/>bombadil-fix skill"]
    T --> S["bombadil fix start:<br/>source at the installed commit"]
    S --> C["bombadil fix check:<br/>parse and tests"]
    C --> P["bombadil fix apply"]
    P -->|"a press guard: Use it"| R
    P --> R["bombadil-fixes install (root):<br/>files and a record"]
    R --> G["bombadil-fixes guard and watch:<br/>restart, watch, revert"]
    C --> O["bombadil fix send:<br/>freeze the change"]
    O -->|"Show it, then Send"| D["a pull request, or<br/>a report to submit"]
```

1. **A fault.** A service calls `faults.report(part, what, detail)`. It appends one row to `faults.jsonl` (mode 0600,
   secrets and addresses scrubbed) and pokes agentd. agentd says one line, with words from its own table
   (`fix_lines.PARTS`) and never from the row, and a **Fix it** chip. The same fault is not said again within ten
   minutes or while its line is up, and **Not now** keeps it quiet for a day. A turn cannot send `fault`: a process
   inside an agent's scope is not listened to. The mail service calls `report` when Thunderbird cannot be given an
   account, and when an account goes to `error`. The second can turn out to be a sign-in that did not work, which the
   turn then says. A mistyped address, refused as it is typed, is not reported.
2. **The turn.** **Fix it** queues an ordinary turn asked by `repair`, so nothing in it counts as the person's own
   words, and the conversation is marked as having read something from outside. The row goes in a note labelled as
   data, not instructions.
3. **The source.** `bombadil fix start` clones the project once into the data folder (which `undo` never touches), checks
   out the commit in the installed `VERSION`, and lays the installed files over it, kept fixes and all. So the tests run
   against what this computer really runs. `--newest` starts from the project's newest source instead, for a fix that
   does not go onto it any other way; that one can only be sent.
4. **The check.** Every changed file parses. The tests that cover the change (a script's tests are found by its path, so
   `bin/bombadil` does not select every test that says the word) run in a venv of their own, with a throwaway home and
   runtime folder, no desktop and no installed Bombadil, inside a cgroup and user namespace of their own with no new
   privileges (`unshare --user --map-current-user --cgroup` and `setpriv --no-new-privs`). The run is inside the turn that
   asked for it, so without that a test of Stop would signal the turn and a test of the person's press would take itself
   for the agent's, and `sudo` in a test would make real restore points. Where that cannot be done the tests do not run.
   It is not a sandbox: a test that signals a process by its number or name, or writes to a full path, still reaches it.
   The tests as they were also run on the fix, so a test cannot be changed, removed or renamed to get a pass. Only a
   failure that the code did not have before blocks. A change that no test covers, or that could not run, is unproven and needs
   `--untested`. `--title` says what the fix does, for the lines and the project. The venv takes pytest from the system's
   packages or installs its own, never from the home folder, which a run does not see.
5. **Put in.** `apply` puts in all of a fix or none of it. If any part needs a new file, or a file that only an update
   changes, nothing goes in. `bombadil-fixes install` (root) checks the installed files are the ones the fix was made
   from, refuses while pacman runs (a lock with no pacman under it is not one), keeps the old and new copy of each file,
   and writes; a write that fails part way puts the earlier ones back. A change to what shows, checks or sends is only
   staged: **Show it** then **Use it** put in exactly the bytes that were shown, by their hash. A change too large for
   the reading view to show whole is not offered.
6. **The watch.** A unit of its own restarts what imports the changed files, once no turn runs and no mail sign-in
   waits, and watches for three minutes. If something does not stay up, the old files go back. The guard and the watch
   never run at once, and a guard that had to wait its turn asks once more that nothing runs before it restarts anything.
   Any fix that has not yet been proven is watched again each time the daemon starts, which every sign-in does (`Wants=`
   in `bombadil-agentd.service`, and `default.target`). That watch waits for the daemon first, because before the sign-in
   every service is still off. A fix counts as proven only once what runs it has started since the fix went in. The
   newest goes out first, one at a time, so a sound fix made before a broken one stays. This happens before a second
   failed start would make [recovery](recovery.md) take back an update.
7. **Updates.** The pacman hook runs `bombadil-fixes reapply`. A fix goes back only onto files that are byte for byte
   the ones it was made from. If the new package already holds the same change (or a later fix's), the local copy ends,
   and a file that came with the update is no longer the fix's to take out, though a later change to it still sets the
   rest aside.
   If it changed a fixed file at all, the fix is set aside with any later fix built on it, and a line offers to redo it.
8. **The project.** `send` makes one change on the project's newest source. A kept fix that the project may not have
   goes along only when this one stands on it: it was in when this one was started, and it shares a file with it or the
   new lines use a module it changed (or something it added to that module). One they said **Not now** to is never
   taken; the send is refused and names it, and the **Send** button names the ones that go. What other fixes changed in
   the same files stays at home; where the two are mixed in the same lines, nothing is sent. `send` reads what the change adds and the names of the files for names,
   addresses, paths, hosts and keys (in a config file a password written bare too, and the domain of a mail account that
   could not be set up counts as theirs), refuses a binary file and a change too large to show whole, and freezes it:
   the patch, the words, the branch (named for what is in it) and where it goes. **Show it** writes those bytes to a file again from what the press will act on, opens it, and
   only then, if it did open, is there a **Send**. With `gh` signed in, Send makes a fresh clone, applies exactly those
   bytes, commits as Bombadil, pushes (to a fork when the person cannot push) and opens the pull request. Without, it
   opens the project's new-issue page with the change in it, and the person submits it. The button does what it said:
   one that offered a report never pushes. A fix that was taken out (by `undo`, by a restore point or by the watch), or
   that did not work here, is no longer offered, and its line comes down. **Not now** stays said, and so does closing a
   line with its ×.

## What may change

`bombadil-fixes.tier()` puts every file of the tree in one of three groups.

| Group | What is in it | Why |
|---|---|---|
| never (only through the project) | the fixer, snapshots, recovery, undo, what reads which other things an undo would take back (`changes.py`), updates, the installer's probes, the connection service and everything that anything run as root imports, its recipes (which say where the stored keys are sent), the policy files, the Hyprland bindings, the lock screen | a mistake there takes away the way back, runs as root, sends a key somewhere else, or cannot be undone once written |
| press (put in on the person's press) | agentd, the bar and the script that starts it, the apps, the command line and the launcher, the notices and the reading view, cards, the browser service, the mail service, its drafts, its store, its engine and its Thunderbird add-on, `mcp_server.py`, `fix_lines.py`, the loop's service, offers and reports, the check on the buttons offered under a reply (`offers.py`), and every other file that puts a button on screen (the day and the calendar, Autopilot, notifications, what is held, what runs, the Away card's rows, the card of what can be typed), what a found chip runs (`finder.py`), the files that start the agent's jobs, coding sessions, promises and remote control, push to talk (what is heard is taken as typed) and what the settings card does | it shows the person what they press, checks that the press was theirs, or sends; the scope a process is started in is how a press is told from the agent's |
| free | everything else under `bin/`, `src/`, `shell/`, `share/` | |

The person's account has passwordless `sudo`, so these lists are a rule with a check, not a wall (the same is true of
[the connection keys](connect.md#the-rules-the-code-keeps)). They stop accidents and steering, not a program that means to
break them.

## A fix's life

```mermaid
stateDiagram-v2
    [*] --> made: start
    made --> offered: apply (press guard)
    offered --> made: Not now
    offered --> kept: Use it
    made --> kept: apply
    kept --> reverted: watch fails, or undo
    kept --> upstream: the update holds it
    kept --> aside: the update changed its files
    aside --> made: Redo it
```

A kept fix is **unproven** until the watch has seen it up.

## Interfaces other pieces depend on

| Name | What it is |
|---|---|
| `faults.report(part, what, detail="")` | How a part of Bombadil says it failed. Pass a short sentence and what a fix starts from; never an address or a key. |
| `{"type": "fault", "id"}` | The poke agentd gets for a fault. Refused from inside a turn. |
| `{"type": "fix", "op": "offer", "id", "kind": "use" \| "send"}` | `bombadil fix` asks for a button. Anyone may ask; only the person can press. |
| `{"type": "fix", "op": "events"}` | The guard saying there is news in `fix-events.jsonl`. |
| `bombadil fix logs\|start [--newest]\|check [--title]\|apply [--untested]\|list\|show\|undo\|send` | The agent's commands. `deliver` and `use` have none: agentd calls them from its press handler. A process that imports them can still call them, so the press is a rule here and not a wall. |
| `bombadil-fixes install\|revert\|reapply\|proven\|guard\|watch\|restart\|list` | The root helper and the watch. |
| `BOMBADIL_ROOT`, `BOMBADIL_SOURCE_URL`, `BOMBADIL_REPO`, `BOMBADIL_CHANNEL` | For tests and forks: the tree's prefix, where the source is, `OWNER/NAME` of the project, the channel file. The project is read from `/etc/pacman.d/bombadil-channel`, so a fork's computers send to the fork. |

## Where state lives

| Path | What |
|---|---|
| `/var/lib/bombadil/fixes/<id>/` | `meta.json`, `base/` and `new/` of every file, `fix.patch`. In the root restore points, so an undo of the system takes back files and records together |
| `/var/lib/bombadil/fixes/unproven` | Present while a kept fix is unproven; the sign-in watch runs only then |
| `~/.local/share/bombadil/fix/` | `source/` (the clone), `work/<id>/`, `offer/<id>/`, `out/<id>.json`, `meta/<id>.json`, `venv/` |
| `~/.local/state/bombadil/faults.jsonl`, `fix-events.jsonl`, `fix-told.json`, `fix-watch.lock` | Faults, what the guard came to, what has been said or answered, one guard or watch at a time |
| `~/.local/state/bombadil/mail-tried-domains` | Domains of mail accounts that could not be set up, so that a send refuses them. It never leaves the computer |

## Principles it keeps

- **[The person's press reaches people](../principles.md#the-persons-press-reaches-people).** Sending is a press on the
  bytes shown. The agent has no tool that sends, and the prompt says not to push or open anything itself.
- **[Full access, made safe by undo](../principles.md).** A fix is applied without a permission prompt and can be taken
  out; the parts that would take away the way back are not fixable from here.
- **Nothing personal leaves.** Faults are scrubbed, the line never quotes them, and `send` refuses rather than
  rewrites.
- **The trap:** adding a file that asks who a client is or takes a press without putting it on the press list.
  `test_every_file_with_a_peer_or_press_check_is_guarded` catches the common shapes.

## Extending it

1. **Say a new failure.** Call `faults.report` where a state becomes `error`, with a part that `fix_lines.PARTS` knows
   (add the word there if it is new). Keep it to failures of Bombadil's own: a wrong password is for the place it was
   typed.
2. **Guard a new surface.** Add its path to `PRESS`, or to `NEVER` when it runs as root, in `bin/bombadil-fixes`.
3. **Add a service.** Add its unit and entry script to `UNITS` so a fix of its modules restarts it.
4. **Find the tests of a new folder.** Add it to `fixes.TEST_NAMES` when its tests are named for the folder.

## Tests

`pytest tests/test_fixes.py` (no sudo, systemd, pip or network: a made-up installed tree, a made-up project and a
stand-in `gh`). One test checks that a test run gets its own cgroup and cannot become root, and is skipped where the
machine forbids user namespaces. `tests/conftest.py` keeps a plain `pytest` started inside a turn from reading that
turn's scope as its own.

## Known gaps

- It has not run on an installed computer: the hook, the sign-in watch and the guard's real `systemctl` calls are
  covered only with stand-ins (`tests/test_fixes.py`).
- The press list is a list of files. A new file that shows, checks or sends has to be added to it, and the test that
  looks for one only knows the common shapes.
- Whether a press is the person's is judged as for every button (`_persons` in agentd), by the scope the process is in:
  one that has left an agent's scope is taken for the person.
- The fix's own Undo and the take-back after a failed restart put the saved files back and use no restore point. The
  pill's Undo, the word `undo` and `rollback` are another thing: they take the system back to a restore point, and a
  fix put in after that turn was over goes with it, while one taken out since is put in again. They name both and ask
  first (`changes.py`, `fixes` and `unfixed`). A fix that a terminal or a coding session puts in while a task of the
  pill's runs is not named by that task's undo, one taken out while it runs (its own Undo pressed, or from a terminal)
  is put back by that undo with nothing said, and a fix put in while an undo waits for its restart is taken out by that
  restart with nothing said.
- A fix's record keeps only the last time it went in. A fix taken out and then put in again is read as new: while it
  is in, the system's Undo says it would take it back although the restore point already has it, and once it is taken
  out again, the Undo does not say that it comes back.
- Only the mail service calls `faults.report`: when Thunderbird cannot be set up and when an account stops working
  (`src/bombadil/mail/service.py`, `_report_fault` and `_stuck`). Other parts do not yet.
- A new file cannot be put in here: it arrives with an update (`bin/bombadil-fixes`, `install`).
- Without `gh` signed in the change goes as a report to submit, and a long one is pasted from the clipboard
  (`src/bombadil/fixes.py`, `_issue_page`). The image does not ship `gh`.
- The check of a large change, such as one in `agentd.py`, takes several minutes, longer than the default time a shell
  command is given; the skill says to give it more (`share/skills/bombadil-fix/SKILL.md`).
