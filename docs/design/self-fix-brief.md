# Bombadil fixes itself

> **Status:** Partly shipped
> **Code:** `src/bombadil/fixes.py`, `bin/bombadil-fixes`, `src/bombadil/faults.py`, `src/bombadil/fix_lines.py`, `share/skills/bombadil-fix/`
> **Design:** this brief and its page, [Bombadil fixes itself](pages/bombadil-fixes-itself.html)
> **Decided by:** the owner asked on 2026-12-26 for Bombadil to fix faults like a failed email setup itself and to get the fix into the core code. The defaults below are picked, not confirmed
> **Verified:** 2026-12-26 against the branch of the pull request that adds it, by reading the code and running `tests/test_fixes.py`

You try to add your email and it does not work. A line above the pill says `Mail hit a problem of its own. Want me to
fix it?` with **Fix it** beside it. You press it. The line says what is happening: Reading what failed, Getting
Bombadil's source, Testing the fix, Putting the fix in. It ends `The fix is in: Mail keeps the server it found. Try it
again.` Then `A fix is ready to send to the project: Mail keeps the server it found`. You press **Show it** and see the
change, and then **Send**. It is a pull request on the project, or, when this computer is not signed in to GitHub, a
report you check and submit. When the
update that holds it arrives, your computer drops its own copy without saying anything.

You did not copy a command, open a terminal or go somewhere else to report it.

This brief adds the half of self-improvement that the [self-improvement brief](self-improvement-brief.md) left out. Its
mender fixes while the person is away, behind a gate, on a budget, and stays designed. This is the repair a person asks
for now, in an ordinary turn, with the restore point every turn has.

## The rules

1. **A fault of Bombadil's own is Bombadil's to fix.** The answer to "it failed" is a fix, or one plain sentence on why
   it cannot be fixed here. It is never a list of commands for the person.
2. **A fix goes in through one door.** `bombadil fix apply` puts in all of it or none, records it, and can take it out.
   A file changed by hand is lost at the next update.
3. **Nothing is put in unproven.** The changed files parse, and no test that passed before fails after, the old tests
   included. The tests run apart from the computer, so a test cannot take the turn that runs it for its own, press for
   the person or make restore points. It is not a sandbox against a test that means harm. A fix that could not be tested says so and is put in only on purpose.
4. **Recovery never goes through the part that broke.** A small program that no fix can change restarts what changed,
   watches it, puts the old files back if it does not come up, and watches again whenever the daemon starts, a sign-in
   included.
5. **An update wins.** A new package that holds the fix ends the local copy. A new package that changed a fixed file at
   all sets the fix aside and says so. A local fix never blocks an update.
6. **The guard stays the person's.** What shows them a button, checks the press or sends is put in only on their press,
   and what runs as root, holds keys or is a way back is never changed here.
7. **Nothing leaves without the person's press on what they saw, and nothing personal leaves at all.** The change is
   frozen, shown, then sent, and the button does what it said. Names, addresses, paths, hosts and keys in it or in its
   file names stop the send, and so does a file that cannot be read or a change too large to show whole; nothing is
   silently rewritten. Another fix goes with it only when this one stands on it, and never one the person declined.

## Build these first

All five are one piece of work, built in one pull request.

### 1. The door

**What you see:** nothing by itself. **Why first:** everything else goes through it. **What changes:** `bombadil fix`
(source at the installed commit, check, apply, list, show, undo, offer to send), `bombadil-fixes` (the part that runs as
root: install, take out, put back after an update, and the watch after a restart), a pacman hook and a unit that starts
with the daemon run it. **Effort:** the largest part.

### 2. The agent knows

**What you see:** asked about a fault, it fixes it. **What changes:** a few sentences of the base prompt, and a skill,
`bombadil-fix`, with the steps. **Effort:** small.

### 3. The fault reaches you

**What you see:** the line with Fix it. **What changes:** a part that fails in a way of its own calls `faults.report`,
and agentd says it once, in words of its own. Mail comes first, when Thunderbird cannot be set up for an account or an account stops working.
**Effort:** small.

### 4. The fix reaches the project

**What you see:** the line with Show it, then Send. **What changes:** agentd holds the press; the sender opens a pull
request with `gh` when the person is signed in to it, and the filled-in issue page when not. **Effort:** medium.

### 5. What a fix may not touch

**What you see:** for the parts that show, check or send (the bar, the apps, the command line, what mail sends), **Show
it** then **Use it** before it goes in; for what runs as root, holds keys or is a way back, `this only arrives with an
update`. **What changes:** two lists in `bombadil-fixes`, with a test that a new press check is on them. **Effort:**
small.

## Where the pieces stand (2026-12-26)

| Piece | Status |
|---|---|
| 1. The door | Shipped, not yet run on an installed computer |
| 2. The agent knows | Shipped |
| 3. The fault reaches you | Partly shipped: the line and the button are built and mail reports a failed setup; no other part reports yet |
| 4. The fix reaches the project | Shipped, not yet run against a real GitHub account |
| 5. What a fix may not touch | Shipped |

## A day with it

At 9 the calendar setup stops with `Setup could not go on just now.` You press Fix it and keep working: the turn runs
like any other, Stop works, and asks you type wait behind it. At 9:12 the line says the fix is in and the bar blinks once
as it restarts. You send it later, from the same line. On Thursday `update` brings a Bombadil that holds the fix, and
`bombadil fix list` says `in Bombadil since an update`. Had the update changed the same file another way, a line would
have said your fix was set aside and offered to redo it, and `bombadil fix show` would still have it.

## Decisions I picked a default for

**Does the fix go in before it is merged?** Yes. You asked for your problem to be solved, and a merge can take days:
`stable` waits three days after `testing` ([releases](../architecture/releases.md)).

**Does a fix wait for a press before it goes in?** Only when it changes what shows, checks or sends. Everything else goes
in when the turn that made it asks for it, as any change the agent makes does, and Undo takes it out. Not taken: a press
for every fix (the person asked for things to be done for them).

**Where does a local fix live?** In the package's own tree, with a record and both versions of every changed file under
`/var/lib/bombadil/fixes`, and a hook that puts it back after an upgrade. Not taken: a second copy of the tree in the home
folder (it cannot reach the system services, and an old whole tree under a new package breaks); building a package
locally (the computer trusts only the project's key, and a newer local version would block real updates); the
generations of the mender (more machinery than a repair needs today).

**How does a fix meet an update?** It goes back only onto files exactly as it found them. Not taken: a three-way merge,
which can be clean and still wrong, and runs new code nobody tested, as root, in the middle of an upgrade.

**Which files can a local fix change?** Files the package already has, under `/usr/share/bombadil`. Not new files: pacman
stops an upgrade when a package brings a file that is already on the disk, so a fix that adds one arrives with the
update. Not the recovery chain, the fixer itself, anything that runs as root, `/etc`, units or hooks: they go to the
project only.

**What proves a fix?** Parsing, and the tests that cover what changed, run on the fix, with the old tests too, and on the
installed code for the ones that fail. Only a new failure blocks. pytest lives in a venv of its own, not on the system.

**How is it sent?** With `gh`, when the person has signed in to it: a branch (on a fork when they cannot push) and a pull
request. Otherwise the new-issue page with the patch, which they submit. Not taken: a token of Bombadil's own; sending
without a press; shipping `gh` in the image today.

## Extends or changes the earlier briefs

- The [self-improvement brief](self-improvement-brief.md) has Bombadil fix itself only while the person is away, behind a
  gate, and never push or open a pull request ([D-1739](../decisions/self-improvement.md#d-1739), replaced by
  [D-2001](../decisions/self-improvement.md#d-2001)). This brief adds a repair the person asks for, through
  `bombadil fix`, and a change that can leave as a pull request on their press. Merging stays theirs. The mender, its
  gate and its budget stay designed.
- "What the person would notice waits for their Use it" ([D-1603](../decisions/self-improvement.md#d-1603)) is narrowed
  for a repair the person asked for: it goes in when the turn puts it in, with Undo, and only the parts that show, check
  or send wait ([D-2002](../decisions/self-improvement.md#d-2002)).
- "Bombadil's own code lands as a new generation beside the old one" ([D-1491](../decisions/limits-and-recovery.md#d-1491))
  is narrowed for a repair on request: both versions of each file are kept instead, and a guard outside what changed puts
  the old ones back.
- The report path of the self-improvement loop (a filled-in issue page, no token) stands; `gh` is used here only when
  the person has signed in to it themselves, and only on their press.

## Cut, and why

- **Fixing by itself, unasked.** The mender's job, with its own fence and budget.
- **A restart of the whole computer to finish.** The services that changed restart; the rest of the desktop stays.
- **Rolling a failed fix back with a restore point.** That takes the whole system back, at the next boot. The door keeps
  the old files and puts them back at once.
- **A three-way merge at update.** See the decision above.
- **A form to report it.** The report is made from what happened.

## What would make it feel like a support ticket instead

A form to fill in; a question about which component failed; a command to copy; a fix that "will arrive in a future
release" with nothing done on this computer; a line about the fix every day after it is done.

## Checked today, and to verify before building

- pacman stops an upgrade that would write a file already on the disk that it does not own, before the hooks run, so a
  fix never adds a file (checked in the pacman documentation and the package's install rules, 2026-12-26).
- Claude Code's default time limit for a shell command is 2 minutes and at most 10, so the skill says to give the check
  more.
- To verify on a computer: the hook, the sign-in unit, the guard's restarts and a real `gh` sign-in.

## The page

[Bombadil fixes itself](pages/bombadil-fixes-itself.html) draws the line above the pill at each step.
