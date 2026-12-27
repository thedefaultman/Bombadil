# What runs, and closing it

> **Status:** Partly shipped
> **Code:** `src/bombadil/running.py`, `shell/CloseButtons.qml`, `shell/CloseTargets.js`, `src/bombadil/launcher.py` (`RUNNING_WORDS`, `_close_action`, `_terminals`, `_window`), `src/bombadil/agentd.py` (`_running_card`, `_running_action`, `_close_window`, `_follow_focus`), `src/bombadil/cards.py` (the `running` source, the `close` button), `share/hypr/bombadil.lua` (Super+Q, Alt+F4)
> **Design:** [Principles](../principles.md); [D-507](../decisions/shell-desk-and-widgets.md#d-507), [D-1900](../decisions/shell-desk-and-widgets.md#d-1900) to [D-1902](../decisions/shell-desk-and-widgets.md#d-1902)
> **Verified:** 2026-12-26 against the branch of this pull request: `tests/test_running.py` and `tests/test_close_buttons.py` (the words and the card against a made-up `/proc` and Hyprland), the headless desktop test (an × is drawn and taken away), and on a real Hyprland in a virtual machine without hardware acceleration: the ×, the question on a busy terminal, the card, `close terminals`, Alt+F4 and agentd stopped

Windows have no title bars, so a terminal had nothing on screen to close it with: Super+Q closed it and nothing said so,
and `close terminal` only put the drawer away. This piece gives the person three ways to close things and one place to
see everything that is running, none of which needs the model.

| Way | What it does |
| --- | --- |
| **×** at a window's top right | Closes that window. It is always there, on terminals and coding session windows. |
| **Super+Q** or **Alt+F4** | Closes the window in front (Hyprland's own bind: it works with every part of Bombadil down). |
| Words in the pill | `close terminals`, `close terminal`, `close terminal 2`, `close window`. |
| The word `running` | A card above the pill with every window and every program that has no window, each with its button. |

## What a person sees

**The ×.** A small quiet circle at the top right of each terminal and coding session window. One tap closes an idle one.
A terminal with work in it does not close: the × grows into `Close htop?`, and a second tap closes it. A second tap
that comes with the first is not an answer, and neither is a tap on a × that slid into the place of the one just tapped.
A window with an install under it (`pacman`, `pacstrap`, the installer) is not closed by the ×, the card or the words,
because stopping an install halfway can leave the system unable to start. Super+Q and Alt+F4 are Hyprland's own and
still close it. The installer on the USB stick does not mind: it runs in a session of its own
([below](#an-install-is-never-cut-off-halfway)).

Windows that draw their own close (Files, the browser) and the apps made on this machine (`Ctrl+W`, and their header's
buttons sit in that corner) have no ×. The card below lists them all, and its `Close` asks `Close tabs?` of a browser
and `Leave call?` of a call.

**The card.** Typed `running`, `what's running?`, `programs`, `what's open` or `task manager`:

```
Running now                                               This computer
Windows
  Terminal 1     runs bombadil remote show        [Show] [Close]
  Terminal 2     idle, in ~/code                  [Show] [Close]
  Terminal 3     idle                             [Show] [Close]
  2 idle terminals   Nothing runs in them.                [Close them]
With no window
  Sunshine       Sunshine is a self-hosted game …         [Stop]
  server.py      left running by an earlier ask           [Stop]
Super+Q closes the window in front.
```

Terminals are numbered in the order they opened, and a number stays with its window, so `close terminal 2` means the
one the card calls Terminal 2. A terminal that runs something says what. A button that needs a second press says so
(`Close htop?`, and every `Stop` becomes `Stop it?`, or `End 3 sessions?` on a remote control that serves three), and only a press after the card has had time to be read counts.

## The rules

Closing has no undo, which is what [principle](../principles.md) "full access, made safe by undo" cannot cover here. So:

- **Work asks twice.** A terminal is idle only when its window has exactly one child, that child is an interactive shell
  (`bash`, `zsh`, `fish`, `sh`, `dash`, started with no script or `-c`), and nothing runs under it. Everything else,
  including what cannot be told (a `footclient` window, whose one server holds them all), is treated as work. A number
  is a name: `close terminal 2` closes Terminal 2 whatever runs in it (short of an install), and a word without one
  only closes what is idle.
- **Stop asks twice, always.** The rows move as programs come and go, so a single press could stop the wrong one.
- **The second press must have read the question.** agentd counts it from 0.6 s after the card that asks was sent, for
  30 s, and it must carry the words the button was saying: if `htop` became `vim` in the meantime, it asks again. The ×
  ignores a tap within 0.6 s of its own question, and one within 0.6 s of the last tap that lands on another window's ×
  in the same spot (`CloseTargets.meant`).
- **An install is not stopped from here** (as with [Stop](agentd.md)). Not its window (any `footclient` window while one
  runs in any of them, since they share a process), not the processes it started (its hooks), and not the `sudo` and
  shells above it. A `Stop` on a job, a timer, a session, a service, an app or remote control first looks for an install
  among what it would end, and says so instead.
- **Nothing is guessed while Hyprland does not answer.** A press or a word then says it could not ask, and no window is
  reported as gone or closed; the card lists no app, service or leftover, since it cannot see which of them have windows.
- **Words that close are the person's.** `close terminals`, `close terminal` and `close window` from a coding session's
  or a turn's process are refused, and so is a press on the card (`_persons`). The agent has a shell for its own. A line
  that ends in a question mark (`close window?`) asks and goes to the model; it closes nothing.
- **`close terminals` closes only idle ones**, and names those it leaves.
- **What a page wrote goes no further.** A window's title stays on the card. The line, the history and the next turn say
  `the browser`, `the call`, `Terminal 2`, so a title cannot put words in front of the model.
- **Only what can be named is listed.** The desktop itself (Hyprland, the bar, agentd and Bombadil's services, sound,
  the portals) is never a row and never has a button. A shell or a multiplexer (`tmux`, `zellij`, `screen`) and what is
  under it is somebody's work and not a program to stop, and neither is whatever started a window. A service or a
  leftover that holds one is not listed, and a press looks again before it stops anything.
- **The keys ask nothing.** Super+Q and Alt+F4 are Hyprland's own, so that they work with everything else down.

## How it works

```mermaid
flowchart LR
    X["the × on a window<br/>(CloseButtons.qml)"] -->|"close_window"| AG["agentd"]
    CARD["a button on the card<br/>(ListFace.qml)"] -->|"card_action"| AG
    PILL["the pill: close terminals,<br/>running"] --> L["launcher.match"]
    L --> AG
    AG --> R["running.Running"]
    R -->|"j/clients, j/monitors"| H["Hyprland"]
    R -->|"/proc"| P["processes, cgroups"]
    R -->|"systemctl --user"| S["user services"]
    R -->|"hl.dsp.window.close<br/>({window = 'address:…'})"| H
```

`running.Running` is Qt-free and has no state but the terminals' numbers and what each row of the last card stands for.
Its parts:

- `windows()` reads Hyprland's clients and monitors. `kind_of` sorts them (terminal, coding session viewer, kit app,
  Files, browser, details, call, other) and drops the mail engine, which the person never uses as a window. `inside`
  reads `/proc` for what a terminal runs, and `installing` finds an install under any window. When Hyprland cannot be
  read, `_blind` is set: closing answers that it could not ask, and `items()` leaves out the apps, services and
  leftovers, since a window's processes would look like programs with none.
- `items()` lists what has no window, from sources that know for sure what they list (below).
- `close_window(address, saw, force)` asks when work would be lost, sends the dispatcher and then waits up to 6 s for
  the window to go. A window that has not gone (it asked something) says so.

**The selector is a table.** `hl.dsp.window.close({ window = "address:0x…" })`. Given a bare string, Hyprland ignores it
and closes the *focused* window, so a test pins the form. `window.kill` is never used: it kills the window's process,
which `foot --server` and Chromium share between windows.

### Where the programs with no window come from

| Source | Listed | Stop does |
| --- | --- | --- |
| Coding sessions (`dev.py`) | Alive ones. One you started by hand, and one that remote control serves (`remote control, working · “set up the build”`, [why](coding-sessions.md#sessions-served-by-remote-control)), is listed with no button | `Dev.end` |
| Background jobs and timers (`jobs.py`) | Running ones | `Jobs.stop` |
| Remote control (`remote.py`) | When its tmux session is up, on its own tmux server or on the default one (one started before it had its own). With sessions being served by it (those under its own tmux session, not those of a `claude remote-control` run elsewhere), the row, its second-press button and the line all say that stopping it ends them: it is the only button near the sessions, which have none of their own | `remote.stop` |
| Apps (`appkit/placement.py`) | A `bombadil-app run` with no window | `placement.close` |
| Your services | `app-*.service` units (apps you or an installer started) and units under `~/.config/systemd/user`. Not the desktop's own, and not one whose processes (by its cgroup) have a window, a shell or a multiplexer | `systemctl --user stop` |
| Left by an earlier ask | Processes still in the scope of a turn that is over (`bombadil-turn-*`), outside every window and not above one, not part of an install, with no shell or multiplexer in them, and not a helper such as `gpg-agent` or `ssh-agent` | SIGTERM, then SIGKILL after 3 s, only to the same processes (pid and start time), looked at again before anything is sent |

A program started from a terminal that was since closed, and one that runs as a system service, are not listed
(see [known gaps](#known-gaps)).

### The × on windows

Hyprland draws no title bar and no decoration it can press, so the × is a small layer surface of its own on the `Top`
layer (above windows, under the bar and its cards), placed at each window's corner. `CloseTargets.js` decides which and
where, as pure JavaScript with its own tests:

- only windows with no close of their own and nothing of theirs in that corner: terminals and coding session viewers;
- none on a window the drawer covers, under a fullscreen window, or where a window above takes the corner (pinned over
  floating over tiled, and between floating windows the one used last; a pinned window covers a drawer's corner too);
- none where the [reading panel](reading-panel.md) lies: on a narrow screen it covers the windows, and an × of theirs
  would show through it;
- on the screen the window is on, from that screen's own corner.

It follows windows the way the desk's cover does (`HyprCover.qml`): on Hyprland's events, and every 400 ms while any ×
is up, since a drag says nothing. Quickshell can bring a window back after it closed, when an answer asked for before
the close arrives after it, and keeps it for good: windows Hyprland has said are closed are left out (`gone`), or an ×
would stand on the bare desktop. Its square is 40 px, big enough for a fingertip, around a 24 px circle. With agentd
down nothing can say what a terminal runs, so terminals have no × until it is back (Super+Q still closes them); a
coding session's viewer loses nothing by closing and keeps its own.

### The card and the words

The card is an ordinary [`list` card](cards-and-pictures.md) with the source `running`, up to 40 rows (more are counted
in a last row). It is drawn when the word is typed, after each press, and when a window opens or closes while it is up.
It is never refreshed on a timer: the list rebuilds its rows, which would move a button from under a finger. For the
same reason an armed button does not change back on its own; after 30 s a press on it asks again. `Show` ends nothing,
so it leaves no trace in the history or in what the next turn is told.

`what's running?` used to open the list of coding sessions in the details drawer; the card lists the sessions among the
rest, and `sessions` still opens that list. An app of yours with one of these names keeps it.

## Extending it

- A new source of programs: add a method on `Running` returning `Item`s with a `kind`, a `_stop_<kind>` method that
  returns an `Outcome`, and add it in `items()`. List only what you can name with certainty, and test what is left out.
- A window that should ask before it closes: `Running._question`.
- A window that should carry an ×, or should not: `CloseTargets.wanted`. Check first that nothing of the window's own is
  in its top right 40 px.
- A program that must never be stopped: `_protected` (with `_HELPERS` and `procs.INSTALLERS`).

## An install is never cut off halfway

A computer can be left unable to start by an install that stops partway: the installer may have erased the disk, and
pacman may have replaced half of the system's files. So each way of ending one either waits, refuses or only hides.
"Install" here means `pacman`, `pacstrap` or `bombadil-install`.

| What ends things | What happens to an install |
| --- | --- |
| The × on a window, the words that close, a button on the `running` card | Refused for a window or program with an install under it (above). |
| Stop (Esc, the Stop chip, `stop`) on a turn | pacman finishes its package, and a `bombadil-install` that is writing runs to its end, before the rest of the turn is stopped ([agentd](agentd.md)). |
| The × on a job on the desk, or Autopilot stopping a job | `<title> has an install running, so I have not stopped it: that would leave it half done.` (`Jobs.stop`) |
| `end <name>` | The same for a coding session (`Dev.end`). |
| Esc in the pill over the installer's drawer | The drawer is slid away and not closed: `The installer is still open. Type install to see it again.` |
| Anything else that opens the details drawer while the installer is in it | It opens beside the installer, which stays. A second click on Details slides both away. |
| `install` typed again | The installer's window is brought forward, or opened again when it was closed. Never a second install. |
| Super+Q, Alt+F4, or a terminal that crashes, on the installer | Only the window goes: the run is in a `tmux` session of its own ([ISO and install](iso-and-install.md#the-run-outlives-its-window)). |
| Ctrl+C, Ctrl+Z, Ctrl+\ in the installer | Nothing, from just after the confirmation. |
| `restart`, `shut down`, `undo`, `redo` | While the installer writes: `Bombadil is still being installed. Try this when it has finished.` |
| The lid, the power button, the sleep key, an idle hour, a restart another program asks for | Held off by `systemd-inhibit` while the installer writes. |

The pieces: `procs.installer`, `procs.units_installing` and `procs.installer_is_writing` say what is an install and
whether the disk is being written; `Stopper` in `procs.py` waits for one; `Launcher.close_details` and `_install` keep
and bring back the installer's drawer; `bombadil-install` moves itself into its session (`held_session`) and turns off
the interrupt keys (`hold_keys`). A new way of ending a program asks one of these before it acts.

## Known gaps

- Not listed: programs started with `nohup` or `setsid` from a terminal that was closed, and system services the agent
  installed with sudo.
- Apps made on this machine have no ×. Close them with `Ctrl+W`, Super+Q, Alt+F4 or the card.
- While agentd is down, terminals have no × (the keys still work).
- The × sits inside the window, so it covers its top-right 40 px for clicks.
- A floating window that was raised without taking the focus may hide or show a × wrongly until the next event.
- Super+Q and Alt+F4 still close a terminal that runs `pacman` by hand.
- Stop does not know a `pacman` that installs into another disk (a `pacstrap` or an `arch-chroot` made by hand): it is
  signalled like a download. `bombadil-install` is known and waited for.
- `close <app>` and reloading an app end what the app runs, an install included. No app that ships runs one.
- The installer does not look at the battery, so a laptop that runs out while it writes stops where it is.
- A browser's own tab and window controls are Chromium's; the browser panel is put away with Super+B.

## How to try it

`pytest tests/test_running.py tests/test_close_buttons.py` needs no desktop, and `tests/desktop/run.sh` draws one ×
on a headless compositor, told where by `qs ipc call closes take` (a bar started for a test only). On a running
machine: open two terminals with Super+Return, run `top` in one, and type `running` in the pill.

`CloseButtons.qml` needs Quickshell, so a change to it is only checked by the desktop test and a real session. Two
things to keep: `visible` must not read the window's own `screen` (Quickshell writes to it as the surface maps, and the
binding loops with nothing drawn), and the closed windows stay left out.
