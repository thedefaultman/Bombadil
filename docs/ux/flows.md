# Flows

> **Status:** Partly shipped
> **Code:** `src/bombadil/agentd.py`, `src/bombadil/launcher.py`, `src/bombadil/providers.py`, `src/bombadil/config.py`, `src/bombadil/signin.py`, `src/bombadil/browser.py`, `src/bombadil/hypr.py`, `src/bombadil/snapshots.py`, `src/bombadil/tips.py`, `src/bombadil/tip_scene.py`, `src/bombadil/remote.py`, `src/bombadil/installplan.py`, `src/bombadil/narrate.py`, `src/bombadil/procs.py`, `src/bombadil/watch.py`, `src/bombadil/desk.py`, `src/bombadil/vitals.py`, `src/bombadil/rest.py`, `src/bombadil/dev.py`, `src/bombadil/away.py`, `src/bombadil/voice.py`, `src/bombadil/persona.py`, `src/bombadil/greet.py`, `src/bombadil/greet_sources.py`, `src/bombadil/jobs.py`, `src/bombadil/paths.py`, `src/bombadil/finder.py`, `src/bombadil/cards.py`, `src/bombadil/sysmap.py`, `src/bombadil/hardware.py`, `src/bombadil/awake.py`, `src/bombadil/cardtools.py`, `src/bombadil/notices.py`, `src/bombadil/outbox.py`, `src/bombadil/notifications.py`, `src/bombadil/proposals.py`, `src/bombadil/apps.py`, `src/bombadil/connect/watch.py`, `src/bombadil/connect/cardmake.py`, `src/bombadil/connect/slack_setup.py`, `src/bombadil/agenda.py`, `src/bombadil/today.py`, `src/bombadil/calls.py`, `src/bombadil/autopilot.py`, `src/bombadil/standing.py`, `src/bombadil/connect/service.py`, `src/bombadil/connect/caldriver.py`, `src/bombadil/connect/calendar_setup.py`, `src/bombadil/connect/tools.py`, `src/bombadil/mail/watch.py`, `src/bombadil/mail/tools.py`, `src/bombadil/appkit/tools.py`, `src/bombadil/appkit/placement.py`, `src/bombadil/loop/`, `shell/shell.qml`, `shell/PillState.qml`, `shell/StatusLine.qml`, `shell/QueueChips.qml`, `shell/SetupChips.qml`, `shell/FoundChips.qml`, `shell/AiCard.qml`, `shell/PersonaCard.qml`, `shell/NoticeChips.qml`, `shell/CardHost.qml`, `shell/MessageFace.qml`, `shell/TaskFace.qml`, `shell/ListFace.qml`, `shell/CardBox.qml`, `shell/CardButton.qml`, `shell/Draft.qml`, `shell/DraftBar.qml`, `shell/Notifications.qml`, `shell/DeskState.qml`, `shell/DeskDrag.qml`, `shell/DeskRail.qml`, `shell/DeskStrips.qml`, `shell/RowsCard.qml`, `shell/WidgetsCard.qml`, `shell/TipsCard.qml`, `shell/PillKeys.qml`, `shell/LevelState.qml`, `share/lock/`, `packaging/bombadil/root/usr/bin/bombadil-key`, `packaging/bombadil/root/usr/bin/bombadil-lock`, `packaging/bombadil/root/usr/bin/bombadil-sleep`, `share/qml/Bombadil/Stone.qml`, `share/qml/Bombadil/TipScene.qml`, `shell/DevState.qml`, `shell/SessionChips.qml`, `shell/SessionPeek.qml`, `shell/LoopState.qml`, `shell/NoticedChip.qml`, `shell/NoticedCard.qml`, `share/apps/noticed/`, `share/apps/mail/app.py`, `share/apps/mail/SendBar.qml`, `share/apps/tips/`, `share/tips/tips.toml`, `share/voice/lines.toml`, `bin/bombadil`, `bin/bombadil-browser`, `bin/bombadil-signal`, `bin/bombadil-check`, `share/zellij/config.kdl`, `packaging/bombadil/root/usr/bin/bombadil-setup`, `packaging/bombadil/root/usr/bin/bombadil-install`, `packaging/bombadil/root/usr/bin/bombadil-rollback`, `packaging/bombadil/root/etc/grub.d/000_bombadil_screen`, `packaging/bombadil/root/etc/grub.d/12_bombadil_recovery`, `src/bombadil/recovery.py`, `src/bombadil/recovery_card.py`, `src/bombadil/recovery_key.py`, `shell/RecoveryCard.qml`, `install/carry.list`, `share/hypr/bombadil.lua`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-agentd.service`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-shell.service`, `iso/airootfs/etc/systemd/system/bombadil-live.service`, `packaging/bombadil/root/etc/claude-code/managed-settings.d/50-bombadil.json`, `packaging/bombadil/root/etc/codex/config.toml`, `packaging/bombadil/root/etc/codex/requirements.toml`, `scripts/test-vm.sh`, `src/bombadil/browserd/tools.py`, `src/bombadil/browserd/hands.py`, `src/bombadil/browserd/leaving.py`, `share/bombadil/leaving.toml`, `shell/WheelRow.qml`
> **Design:** [How Bombadil should feel](../design/ux-brief.md#the-rules), [Riding with Bombadil](../design/passenger-brief.md#the-rules), [The desk](../design/widgets-brief.md#the-rules), [Bombadil, installed](../design/installed-os-brief.md#the-rules), [Building on Bombadil](../design/dev-brief.md#the-rules), [Bombadil's voice](../design/voice-brief.md#the-rules), [Messages and connections](../design/messages-and-connections.md#the-rules), [Tips, and the desk after boot](../design/tips-and-desk-defaults-brief.md#shaping-your-desk)
> **Verified:** 2026-12-26 for flow 42, by reading the code in the working tree of that day; it was not run on a desktop. Before that: 2026-12-25 for flows 30 to 34, for the start hook in flow 1, the new words in flow 11, the drivers, the lock and safe graphics in flow 13, the drivers in flow 23 and the count in flow 24, by reading the code in the working tree of that day; nothing of these was run for this page, and nothing in them was seen on a real computer ([what only a real laptop can prove](../architecture/hardware.md#what-only-a-real-laptop-can-prove)). Flows 36 and 37, and what flows 13, 24 and 33 say about a failed start and the recovery key, were added on 2026-12-25 and checked by reading the code and running the tests; no VM run was complete when written. Flow 39, and the note's part of the launcher words, were added on 2026-12-25 and checked by reading the code and running the tests, not seen on a running desktop. Flow 31 was read again on 2026-12-26, after the change that keeps a plugged-in laptop awake with its lid closed, against the logind file, the udev rule and the code; no lid was closed. 2026-11-09 against `main` at `ca7f80a` for flows 17 and 18, the intro and the Code and Design lines, and for what flows 1, 3, 10 to 14 and 16 say about coding sessions, the Away card, the launcher words and their order, Tab, the stone, `Needs you`, the drop row, the limit codes, lingering and the time a picture may take; the failure rows of flow 17 were also run, with `Dev` and the launcher against a stand-in zellij and with none on the path. Flows 2, 4 to 9 and 15, and the rest of flows 1, 3, 10 to 14 and 16, were verified on 2026-11-08 against `main` at `7176e55`; the difference between the two commits was read and changes none of what they describe except as named; what changed up to `f0485c2` (the name card and the greeting, the word `voice`, and the words and places they moved) was added to flows 1, 2, 10, 11, 13 and 18 and in flow 19, and checked against that commit; what changed from `f0485c2` to `24c836c` (the connections, the notices and cards of messages and tasks, the bar's own notification server in place of `mako`, and the launcher words for them) was added to flows 1, 11, 15, 16 and 17 and as flows 20 and 21, and checked against `24c836c`; what changed from `24c836c` to `7d17600` (keeping a widget on the desk, When needed and Off, the Widgets card and its words, and the calm Machine) was added to flows 11 and 12 and as flow 22, and checked against `7d17600`; what changed from `7d17600` to `7d37bc5` (the installer's questions, the disk password and the refresh, the pill's keys answered inside the bar, the stone's cue in place of a knock that never stops, the Tips card and the Tips app, `bombadil remote` and `bombadil snapshot`, and the launcher words `tips`, `remote` and `install`) was added to flows 1, 3, 7, 11, 12, 17, 19 and 22, rewritten as flow 13 and added as flows 23, 24 and 25, and checked on 2026-11-12 against `main` at `7d37bc5` by reading the code at that commit (and the tests only where a row names them); a second pass on 2026-11-12 read flows 13, 23, 24 and 25 again against `bombadil-install`, `bombadil-rollback`, `bin/bombadil` (`snapshot`), `src/bombadil/remote.py`, `src/bombadil/tips.py` and `share/qml/Bombadil/Stone.qml`, and corrected what it found; nothing was run (no installer, no virtual machine, no `bombadil remote` against a real Claude Code, no bar), so what the installer, the GRUB screen and remote control say is what the code says, and what the headless pictures show is as it was; the day, Join and connecting a calendar were added to flows 11, 19, 20 and 21 and as flows 26 and 27 on 2026-12-25, by reading the code of the branch of the pull request that adds them (its tests were read where a row or a list names them, and nothing was run); on the same day flow 28, which came with promises and Autopilot in pull request 55, and the line before a meeting in flow 26 were read against that branch once it had both, and with them what flows 11, 13, 15, 21, 24, 26 and 27 say about calendars, `Tab`, the Autopilot words and the files that are carried; flow 29 came with the loop in pull request 56, and its numbers, words and rows were read against `src/bombadil/loop/`, `src/bombadil/launcher.py` and `shell/LoopState.qml` on the same day, on the branch that has all three, and with them what flows 11 and 21 say about the order of the words, `Tab`, what it completes and the rows of `Connected here`, and what flows 10 and 17 say about the history; after pull request 58 and the last changes to the day, still the same day, flow 18 on a return and a routine's row, the words a project never takes in flow 17, and in flows 26 and 27 the question, the line before a meeting and how a calendar is connected were read again in the code; nothing was run. Flow 38, and the sentences in flows 9, 15 and 21 that point at it, were added on 2026-12-25 and checked against the code at `71726f3`, on the hands' branch before it came to `main`: the code was read, the tests were run by the people who built it, and no desktop was seen. After a round of fixes flow 38 was read again that day against `44f103f`, and after a second one against `9635d26`, with the pictures of the try on Hyprland. What flows 3, 5, 6, 7 and 35, and single rows of flows 10, 16 and 22, say about several asks running at once was read in `src/bombadil/agentd.py`, `src/bombadil/launcher.py`, `shell/PillState.qml` and `shell/QueueChips.qml` on 2026-12-25; no desktop was seen. On 2026-12-25 the model and effort lines in the provider switch, the conversation and the launcher-word flows were changed and checked against the change that adds them. On 2026-12-26 flow 41 was written, and the lines of flows 2 and 35 on the Wi-Fi chip and the click on the clock changed, from the change that adds [quick settings](../architecture/quick-settings.md). The same day flow 41 and, in flow 31, the minute a closed lid waits after the charger goes were changed from the code that fixed that change; nothing was run.

A flow is one thing a person does, followed from the first key to the last thing they see. This page follows forty-two: first boot, signing in, asking for something, a package step, stopping, asking for more, undo, building an app, the browser, the details drawer, the launcher words, the desk, installing, the AI resting, mail, a picture card, coding sessions, the Away card, the name card and the greeting, a message with its reply and the press, connecting a service, keeping a widget on the desk with the Widgets card, refreshing from a newer image, the Tips card and the Tips app, steering the computer from a phone, the day with its calls, connecting a calendar, being told when something is done, a repeat becoming a word, locking the screen and coming back, closing the lid, asking what works on this computer, a black screen, connecting headphones, updating the computer, a start that does not work, the recovery key, the machine working in the browser with the person taking over, jotting a note, and reading a long answer. Each section says what the person wants, draws the components and messages that carry it, lists what is on screen at each step and then lists what the person sees when it goes wrong. The surfaces and the stone's states are described once, in [the interaction model](README.md#the-surfaces), and the keys and timings behind them in [keys and timings](keys-and-timings.md); this page links to them instead of repeating them. Under `BOMBADIL_REDUCE_MOTION=1` every movement of the bar has a still form ([MOTION.md](../MOTION.md)); the slides of the windows and panels named below are Hyprland's own and are not covered. The pictures in `docs/screens/pill/` and `docs/screens/resting/` come from the headless desktop test: it starts the real bar, agentd and the Claude Code CLI in a headless compositor against a scripted stand-in for the API (`tests/desktop/driver.py`, `tests/desktop/fake_api.py`), so the model's side of every picture is scripted (`install ffmpeg`, `make me a password manager`, `set up docker` and `tell me a joke` each have a script), while the launcher words and the `!` command in them are answered by the real agentd. The two pictures in `docs/screens/vm-fixes/` come from the VM smoke run instead (`docs/screens/vm-fixes/drawer-smoke.log`). The three pictures in `docs/screens/browser-hands/` are of the whole desk on Hyprland in an emulated virtual machine, with a stand-in for the model and a page made for them. The dot at the pill's left end in the `pill/` and `vm-fixes/` pictures stands in for the stone that `share/qml/Bombadil/Stone.qml` draws; the six `resting/` pictures show the stone. No picture of a coding session, of the Away card, of the name card, of a message card or of the Widgets card is committed to `docs/screens/`: the headless test checks the five from the messages and the pixels of the real bar, and a message card with a real pointer and real keys ([flow 17](#17-coding-sessions), [flow 18](#18-away), [flow 19](#19-the-name-card-and-the-greeting), [flow 20](#20-a-message-a-reply-and-the-press), [flow 22](#22-keeping-a-widget-on-the-desk-and-the-widgets-card)). A step that is only designed says Designed and links its brief.

## 1. First boot and setup

**The person wants** to turn the computer on and start using it with an AI account they already have.

```mermaid
sequenceDiagram
    actor U as person
    participant G as greetd
    participant H as Hyprland
    participant S as systemd user manager
    participant A as agentd
    participant P as the pill
    G->>G: wait for the graphics driver, 8 s at most
    G->>H: start-hyprland as user, no login screen
    H->>S: start hook: import the environment, restart agentd and the shell
    S->>A: start the unit
    A->>A: no user config file, so access is choose
    S->>P: start the bar
    P->>A: connect over the socket
    A-->>P: status, entries, setup (choose), dev
    U->>P: tap Claude or Codex
    P->>A: setup_action provider:claude
    A->>A: save the choice, check_access
    A-->>P: setup (signing_in or ready)
```

1. The image starts the desktop as the user `user` without a login screen (`packaging/bombadil/root/usr/share/bombadil/greetd/config.toml`; `iso/airootfs/etc/systemd/system/bombadil-live.service` creates the user with an empty password and turns on lingering for it, so that the user's own systemd, and the coding sessions in it, outlive a crash of the compositor). Before it, greetd waits until the graphics driver has the screen, for 8 seconds at most. The `hyprland.start` hook in `share/hypr/bombadil.lua` imports the session's environment, asks `bombadil-lock --again` whether this desktop has to be locked first (never on the first start of a boot, [flow 30](#30-locking-the-screen-and-coming-back)), and then restarts `bombadil-agentd` and `bombadil-shell`. The two are user services (`packaging/bombadil/root/usr/lib/systemd/user/bombadil-agentd.service` and `bombadil-shell.service`) that systemd starts again one second after they die. The same hook starts `bombadil-idle.service`, which dims and locks the screen when nobody is there, starts `foot --server`, which the windows of coding sessions use ([flow 17](#17-coding-sessions)), and restarts the units of Mail and of the browser service with the session's environment, since each needs this session's display. No notification daemon is started: the bar's own notification server owns the session's notification name ([flow 20](#20-a-message-a-reply-and-the-press)). The hook is the only thing in this repository that starts the two at login; `bombadil-setup` can restart agentd by hand (step 6) ([the session stays alive](../architecture/session-services.md#the-user-units)).
2. The pill appears with the placeholder `Starting` and the stone in its `starting` face until agentd answers.
3. agentd has no user config file (`~/.config/bombadil/config.toml`) and `BOMBADIL_PROVIDER` is not set, so it is not "chosen" and its setup state is `choose`. The line reads `Which AI should run this computer?`, two big chips read `Claude` and `Codex`, the stone is in its `needs` face and the placeholder is `Ask anything`.

   ![The first-boot question over a black desk](../screens/boot-and-wallpaper/before-black-desk.png)

   *The question, the two chips and the pill on a black ground. The picture is from the boot work in [boot and the wallpaper](../design/boot-and-wallpaper.md).*

4. The person taps a chip, or types `claude` or `codex` into the pill: while the state is `choose`, `AgentD.handle` reads a provider name as the answer. agentd writes `provider = "<name>"` to `~/.config/bombadil/config.toml` (`config.save_user` writes `provider`, keeps `explain` and the `[models]` table, and writes `model` only if the config file named one), and checks whether that provider's CLI is signed in.
5. Signed in: the line reads `Claude is ready. Ask me for anything.` and fades by itself. The exception is a machine with no `persona.toml` yet, which is the first sign-in: the name card comes up in its place and asks `What should I call you?` ([flow 19](#19-the-name-card-and-the-greeting)). Not signed in: the sign-in starts at once and the person is in [flow 2](#2-signing-in-to-a-provider-from-the-pill). Once setup is ready and the desk is calm (the ready line has faded and no name card is up), the Tips card comes onto the right rail with the first tip to try ([flow 24](#24-the-tips-card-and-the-tips-app)).
6. The terminal fallback is `bombadil-setup`, run by hand from a terminal (Super+Return). It asks `Which AI should run this computer?` with a numbered list, installs the CLI with `sudo npm install -g` if it is missing, asks agentd to pick and sign in (`bombadil provider <name>`), and, when agentd does not answer, writes the config file itself, runs the CLI's own login with `BROWSER=bombadil-browser` and restarts the agentd unit (`systemctl --user restart bombadil-agentd`). Nothing on `main` starts it.

Wi-Fi networks as chips with the password typed in the pill and a first-day hint line are Designed ([How Bombadil should feel, build these first](../design/ux-brief.md#build-these-first)). The three example chips will not be built: the Tips card and the Tips app took their place ([flow 24](#24-the-tips-card-and-the-tips-app)). The two earliest pictures of the desk, `docs/screens/first-boot/desktop-bar.png` and `docs/screens/vm-fixes/drawer-closed-by-esc-in-pill.png`, show an earlier terminal wizard instead of this question; [the interaction model](README.md#screens) says so.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| agentd has not started yet | `Starting` and a rolling stone (one slow pulse of the stone under reduced motion) for the length of the boot window, then the `offline` face and the placeholder `Waiting for agentd…`. The bar keeps trying the socket ([keys and timings](keys-and-timings.md#the-bar)). Enter shows `Not connected to the agent yet.` and the text stays in the field | `shell/shell.qml`, `shell/PillState.qml` (`submit`, `_offline`) |
| The screen stays black | Nothing. The menu has a second way in, `Bombadil (safe graphics)` ([flow 33](#33-a-black-screen-and-safe-graphics)) | `iso/efiboot/loader/entries/`, `packaging/bombadil/root/etc/grub.d/11_bombadil_safe_graphics` |
| The chosen CLI is not installed (the image installs both, a development machine may not) | Nothing at the choice: the state goes to `ready` with no line. The first ask ends with the error `claude is not installed yet: press Super+Return and run bombadil-setup` | `src/bombadil/agentd.py` (`check_access`, `turn`), `scripts/build-iso.sh` |
| The person types something else while the question is up | The text is queued as a prompt and the setup line stays. It runs after the choice and the sign-in | `src/bombadil/agentd.py` (`handle`, `_runnable`) |
| The person presses Esc or waits | The question stays: only finished lines fade or go with Esc, and a setup line is not one. A launcher answer replaces it for a few seconds and it comes back | `shell/PillState.qml` (`_putLineAway`), `shell/StatusLine.qml` |
| `bombadil-setup` when agentd does not answer, and the CLI's login fails (no network, say) | The script stops there with the CLI's own message (`set -e`), before it restarts the agentd unit and before it prints `Done. Type in the pill at the bottom of the screen.` | `packaging/bombadil/root/usr/bin/bombadil-setup` |

## 2. Signing in to a provider from the pill

**The person wants** to connect their Claude or Codex account without leaving the screen and without copying a code.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant C as provider CLI in a pty
    participant B as bombadil-browser
    participant W as browser panel
    U->>P: tap Sign in, or type sign in
    P->>A: setup_action signin
    A->>C: run the login with BROWSER=bombadil-browser
    C->>B: open the sign-in URL
    B->>A: open_url, with the sign-in id
    A->>W: new tab on port 9222, slide the panel in
    U->>W: sign in on the provider page
    W->>C: the page returns to localhost
    C-->>A: exits 0, signed_in confirmed
    A-->>P: setup ready, Signed in to Claude. Ask me for anything.
```

The way in is any of: the first-boot chip ([flow 1](#1-first-boot-and-setup)), the `Sign in` chip while signed out, the words `sign in`, `log in`, `login` and their variants, `use codex`, `switch to claude` and `sign in to codex`, a prompt typed while signed out (the prompt waits and the sign-in starts), and `bombadil signin [provider]` in a terminal.

1. agentd first checks that the provider's sign-in host answers (`platform.claude.com:443` or `auth.openai.com:443`). The line reads `Opening the Claude sign-in` with a `Cancel` chip, and the stone turns (`working`).
2. `signin.SignIn` runs the CLI's login in a pseudo-terminal 50 rows by 1000 columns, with `$BROWSER` set to `bin/bombadil-browser`. The CLI hands its URL to that command, which sends `open_url` to agentd; agentd opens the page in the browser panel ([flow 9](#9-the-browser-panel-and-a-link-from-the-terminal)). The browser panel slides in with the page, and the line reads `Sign in to Claude in the browser`, still with `Cancel`.

   ![The browser panel over the desk](../screens/first-boot/browser-panel.png)

   *The panel as it looks when it slides in. It is a search page, not a sign-in page: no picture of a sign-in is on `main`.*

3. The person signs in on the page. Claude's automatic flow and Codex return to a small server the CLI runs on localhost; the line reads `Finishing the Claude sign-in`. Claude's manual flow ends on a page that holds a code in the tab's address (`code#state`): agentd reads the address through the debugging port and types the code into the CLI's prompt itself, so nothing is copied.
4. The CLI exits 0 and agentd confirms with the provider's own check. The panel slides away and the page's tab closes; a lone tab becomes a blank one, because closing the last tab would quit the browser. The line reads `Signed in to Claude. Ask me for anything.` and fades by itself. On a first sign-in, when there is no `persona.toml` yet, the name card carries that line instead and reads `Signed in to Claude. What should I call you?` ([flow 19](#19-the-name-card-and-the-greeting)). Prompts that waited for the sign-in run, in the order they were typed.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| No network | `No internet. Connect to a network to sign in to Claude.` in an error tone, the stone in its `needs` face, chips `Wi-Fi` and `Try again`. `Wi-Fi` opens the quick settings at **Wi-Fi** (`Opened Wi-Fi.`), where a press on a network joins it, or says `Wi-Fi settings need NetworkManager, which is not installed.` agentd keeps looking and starts the sign-in by itself when the host answers | `src/bombadil/agentd.py` (`start_signin`, `_wait_online`, `OFFLINE_POLL`), `src/bombadil/launcher.py` (`_wifi`) |
| The person hides the panel (Super+B) | `The Claude sign-in is waiting in the browser`, chips `Show sign-in` and `Cancel` | `src/bombadil/agentd.py` (`_describe`), `src/bombadil/signin.py` (`_look`) |
| The person closes the page's tab, or the browser | `The Claude sign-in page was closed`, chips `Open it again` and `Cancel`. The CLI is still waiting; the chip opens the address in a new tab | `src/bombadil/signin.py` (`show`) |
| The browser is slow, missing or will not open the page | The sign-in waits anyway, because the CLI does. The line says the page was closed when no tab shows. If the CLI then fails, the reason names the browser trouble when the CLI said nothing | `src/bombadil/signin.py` (`_maybe_open`, `_trouble`), `src/bombadil/browser.py` |
| Cancel (the chip, Esc, the word `stop` or `cancel`) | `Cancelling the Claude sign-in`, then `Sign-in cancelled.` Prompts that waited for it are dropped and their chips go. If the stored login is still good, the state returns to ready without a line | `src/bombadil/agentd.py` (`stop`, `_run_signin`, `_drop_waiting`) |
| The sign-in waits on its page past its time limit | `The Claude sign-in timed out.` in an error tone with the chips `Sign in` and `Use Codex instead`. `BOMBADIL_SIGNIN_TIMEOUT` sets the limit ([keys and timings](keys-and-timings.md#agentd-and-the-launcher)) | `src/bombadil/signin.py` (`TIMEOUT`), `src/bombadil/agentd.py` (`_describe`, `_run_signin`) |
| The CLI exits with an error | `Could not sign in to Claude: <reason>.` and the same two chips. The page stays on screen so the person can read it | `src/bombadil/signin.py` (`run`), `src/bombadil/providers.py` (`SIGNIN_ERRORS`) |
| Codex when the person is already signed in | `You are already signed in to Codex.` A new `codex login` revokes the stored login as it starts, so agentd does not run it | `src/bombadil/agentd.py` (`signin_asked`), `src/bombadil/providers.py` (`login_replaces`) |
| The login is gone in the middle of a turn | `Claude signed you out.` and the sign-in starts. The prompt goes back to the front of the queue once and runs after the sign-in, told what the first try had done. If it runs again and gets the same answer, the CLI's own words show and agentd does not loop | `src/bombadil/agentd.py` (`_signed_out_turn`) |
| Someone runs `/login` in a terminal while agentd says signed out or offline | agentd sees the sign-in URL arrive, shows the page in the panel and watches for the login file to change. The line reads `Sign in to Claude in the browser` | `src/bombadil/agentd.py` (`open_url`, `_watch_external`) |
| The person switches provider (`use codex`) | The old sign-in ends, the choice is saved, the other provider is checked, and the conversation starts again because it belongs to the first provider. A chosen model or effort that no config file holds is dropped, and the other provider starts on its own configured or default model. A turn that has already begun finishes with the AI it began with, in that AI's conversation, even if its CLI had not started yet | `src/bombadil/agentd.py` (`choose`, `turn`) |

## 3. Asking for something

**The person wants** to say what they want in a sentence and have the machine do it, knowing it can be taken back.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant S as snapper
    participant C as provider CLI
    U->>P: type a sentence, Enter
    P->>P: the line reads On it
    P->>A: prompt
    A-->>P: queued, then event turn_start
    A->>S: sudo snapper create, turn n and the prompt
    A-->>P: event snapshot
    A->>C: start in a systemd scope, prompt on stdin
    C-->>A: stream of steps and results
    A-->>P: events status, tool, tool_result
    A-->>P: event turn_end with line and summary
```

1. The person taps Super (or presses Alt+Space, or clicks the pill; the keys are in [keys and timings](keys-and-timings.md#keys), and the two key presses are the bar's own global shortcuts, so the first letters typed after a tap are the pill's), types and presses Enter. `PillState.submit` shows `On it` before agentd has answered, and the pill gives the keyboard back.

   ![install ffmpeg typed in the pill](../screens/pill/01-typed.png)

   *The scripted prompt in the field, with the stone's stand-in dot still green.*

   ![On it above the pill](../screens/pill/02-on-it-150ms.png)

   *`On it` above the pill, a moment after Enter in the scripted run.*

2. agentd sends `turn_start` first, so something true is on screen before snapper runs. Where snapper is configured (`/etc/snapper/configs/root`), the line reads `Saving a restore point` while snapper creates `turn:<n>: <prompt>` (the start of the prompt) in the `number` cleanup class, and `snapshot` carries its number. A task that starts while another runs takes none: it shares the first one's restore point ([several tasks](../design/several-tasks.md#restore-points-and-undo)). The installer configures snapper to keep at most 30 of them when its cleanup timer runs ([flow 13](#13-install-to-disk)). The restore point is the one `Undo` takes the system back to; for your files it uses two restore points of the home folder, taken before the CLI starts and after the turn ends, or, for tasks that run together, after the last of them ([flow 7](#7-undo), [restore points](../architecture/restore-points.md#retention-and-pruning), [undo for your own files](../architecture/home-undo.md)).
3. agentd starts the provider CLI in its own systemd scope and writes the prompt to its standard input. It sets `BROWSER`, `BOMBADIL_OS`, `BOMBADIL_TURN` and `BOMBADIL_SOCKET` for the turn, and `BOMBADIL_TURN_SNAPSHOT` when a restore point was taken. `BOMBADIL_OS=1` marks the machine's own agent: the coding tools' hooks and `bin/bombadil-signal` skip a process that carries it, except a session that [remote control](../architecture/coding-sessions.md#sessions-served-by-remote-control) serves ([flow 17](#17-coding-sessions)). Claude is asked for Sonnet (`--model claude-sonnet-5-5`, from `config.DEFAULT_MODELS`) unless the config file names a model or the person said `use opus` ([flow 11](#11-the-launcher-words-and-completing-with-tab)); Codex has no default model here and keeps its own. The turn's log row records the model. The line reads `Waiting for Claude` until the first word comes.
4. The line follows the agent's work in the present tense: `Installing ffmpeg`, `Building Passwords, 12 lines`. Seconds appear after the first. A step that touches the system gets an amber edge and a step no restore point can undo gets a red edge, each with its exact command ([flow 4](#4-a-system-step-that-needs-a-package)). A plan of two steps or more, or a step that touches the system, also fills the `Now` card on the desk ([desk](../architecture/desk.md)).
5. The turn ends. The line is the first of: `Stopped while …` for a stop, the cut-off line when the account's limit stopped the turn halfway ([flow 14](#14-the-ai-resting)), the error when the turn failed or had no reply, the agent's reply, the narrator's summary (`Updated the system and installed ffmpeg.`), `Done.`. When the turn changed something, the line stays until the next prompt and carries `Undo` and `Details`. An answer longer than the line shows gets `Read` and stays until it is read ([flow 40](#40-reading-a-long-answer)). When nothing changed it fades by itself ([keys and timings](keys-and-timings.md#the-line-and-the-picture)). A receipt picture follows a turn that changed the network, the disks, the sound, the screens or a service, unless other tasks ran with it. While other tasks still run, a task that ends shows its words over their line and stays as a `done` chip ([flow 6](#6-asking-for-more-while-one-runs)), and the closing line is the last one's. When something is left that the person did not ask for, up to three next-step buttons stand under the line, such as `Set up mail`: a press sends the button's words as the next ask, and the line stays with them until then. A long ask may run helpers and a workflow and take its time: the line says what each step is doing, and Esc stops all of it ([acting and offering](../design/acting-and-offering.md)).

   ![The finished line with Undo and Details](../screens/pill/04-ffmpeg-done.png)

   *The scripted reply on the closing line, with `Undo` and `Details` at its lower right.*

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| agentd restarts while next-step buttons are up | The buttons go with the lost connection; a press that reaches a new agentd all the same is answered `That button is old, so nothing was done.` | `shell/PillState.qml` (`lost`), `src/bombadil/agentd.py` (`_offer`) |
| agentd is not there | Enter shows `Not connected to the agent yet.` in the line and the text stays in the field. A press on `Undo`, `Details`, a chip, the `×` of a queued ask or the stone flashes the same sentence for a moment. Esc flashes it only while a sign-in is showing: Esc is Stop only for a running turn or a sign-in, and a bar that has lost agentd has no running turn, so the stone is not a Stop button either | `shell/PillState.qml` (`submit`, `_offline`, `lost`, `stoppable`) |
| agentd restarts during a turn (a crash, which systemd answers one second later, or `systemctl --user restart bombadil-agentd`) | `Lost touch with the agent. Reconnecting.` for 8 s while the bar keeps retrying the socket, and then the line fades. The new agentd has no turn running and an empty queue, so its first `status` has `busy` false and the line does not change to `Working`. The conversation and the session's model carry on (see `The conversation is gone` below) | `shell/PillState.qml` (`lost`, `handle`), `shell/shell.qml`, `src/bombadil/agentd.py` (`_load_state`) |
| The bar restarts while agentd runs a turn (`systemctl --user restart bombadil-shell`, Super+Ctrl+Esc) | The first `status` it gets has `busy`, the newest turn's number and a row for each task, so the line reads `Working`, or the step agentd last sent, and the tasks go on | `shell/PillState.qml` (`handle`) |
| The AI is not ready (first boot, signed out, offline) | The prompt waits as a `next` chip, the setup line stays, and the prompt runs when the state is `ready` ([flow 2](#2-signing-in-to-a-provider-from-the-pill)). A prompt that starts with `!` does not wait | `src/bombadil/agentd.py` (`_runnable`), `shell/PillState.qml` (`submit`) |
| The provider CLI is missing | The error `<binary> is not installed yet: press Super+Return and run bombadil-setup` on the closing line, with no step run | `src/bombadil/agentd.py` (`turn`) |
| snapper fails | The turn still runs, with no restore point. The error `no undo point for this turn: snapper failed (…)` reaches the line only when the turn has no reply; otherwise it is in `Details` only | `src/bombadil/agentd.py` (`turn`), `shell/PillState.qml` (`turn_end`) |
| No snapper (the live image, a development machine, `snapshots = false`) | No `Saving a restore point` step and no restore point. The `Undo` button still appears on a changed turn, because no shell file reads the `snapshots` flag of `status`, and pressing it answers as [flow 7](#7-undo) says | `src/bombadil/snapshots.py` (`available`), `shell/StatusLine.qml` |
| The provider goes quiet | After a quiet spell with no output, no tool running and nothing working in the background (six times longer for Codex): `Claude is not answering; check the connection`. The line returns to `Thinking` when output resumes | `src/bombadil/agentd.py` (`watchdog`, `NO_PROGRESS_SECS`), `src/bombadil/providers.py` (`quiet_factor`) |
| The account's limit | A used-up plan window or spending cap, which `providers.limit()` recognises (on a 429, the CLI's own code `usage_limit_reached` is enough to say so unless the throttle's own words say otherwise, see [flow 14](#14-the-ai-resting)), does not end the turn with an error. The turn is cut off, the ask goes back to the front of the queue under the same id, the machine rests and the line says when the AI is back ([flow 14](#14-the-ai-resting)). Only a failed result that names a limit but that `limit()` does not recognise as the account's gets `This account has hit a usage or spending limit. Try again after it resets, or raise the limit.` and the first line of the provider's own message. A rate limit says `The provider is rate limiting requests; try again in a minute.` | `src/bombadil/agentd.py` (`_refusal`, `_refused`, `_rest_turn`, `_limit_text`), `src/bombadil/providers.py` (`limit`) |
| The conversation is gone | The error gets the suffix `(the previous conversation is gone; the next prompt starts a new one)`. agentd keeps the conversation id in `agentd-state.json` under the runtime directory (`paths.runtime_dir()`, `/run/user/<uid>/bombadil`). It survives an agentd restart and is lost at a reboot or a new login, which clear that directory | `src/bombadil/agentd.py` (`_on_event`, `_load_state`, `_save_state`) |
| A command fails inside the turn | `Details` shows `│ failed (exit N)` under a step that failed by itself; a command that Stop ended shows `│ stopped` instead ([flow 5](#5-stopping-a-turn)). The narrator counts a step as done when it starts, so a turn with no reply from the agent can still close with `Updated the system and installed ffmpeg.` and an `Undo` button after a failed install | `src/bombadil/narrate.py` (`Narrator._set`, `summary`), `src/bombadil/watch.py` (`STOP_CODES`) |

## 4. A system step that needs a package

**The person wants** a program the computer does not have, installed without being asked for permission and without a surprise.

```mermaid
sequenceDiagram
    participant C as provider CLI
    participant A as agentd
    participant N as narrate.py
    participant P as the pill
    C->>A: tool call, sudo pacman -Syu --noconfirm --needed ffmpeg
    A->>N: Narrator.on_event
    N-->>A: Updating the system and installing ffmpeg, risk system, the command
    A-->>P: event status with risk, command, because
    P->>P: amber edge, command under the line
    C-->>A: tool_result, then the reply
    A-->>P: event turn_end, summary Updated the system and installed ffmpeg.
    P->>P: Undo and Details on the line
```

The system prompt tells the agent to install with `sudo pacman -Syu --noconfirm --needed <packages>`, never `pacman -Sy` alone, and, because that also updates every other package, to say so in one plain sentence before it runs it; to say in one short sentence why before each step that changes the machine; to tell the person a restart is needed when an upgrade replaced the kernel; to set the time zone with `sudo timedatectl set-timezone <Area/City>` when the person names one; and to reply in one or two sentences when it did something, and in full, with a few marks, when asked for something to read (`system_prompt` in `src/bombadil/providers.py`). Nothing pauses for permission: both CLIs run with full access, and the marks exist so that Esc is in reach.

1. The restore point was taken at the start of the turn ([flow 3](#3-asking-for-something)). Before the command runs, the line reads `Updating the system and installing ffmpeg` with an amber edge on its left and the exact command under it in monospace, cut when it is long. The `-Syu` form is read as an update plus an install (`_pkg_step` in `src/bombadil/narrate.py`); a command with `-S` and no `u` reads `Installing ffmpeg`.

   ![Installing ffmpeg with an amber edge and the command](../screens/pill/03-installing-ffmpeg.png)

   *The scripted run's command is `sudo pacman -S --noconfirm --print ffmpeg; sleep 4`, a dry run with a pause, so nothing is installed. It uses `-S`, not the `-Syu` form the agent is told to use, so the picture reads `Installing ffmpeg`, and the line is narrated as an install all the same, as the first row of the table below says.*

2. The agent's own sentence from just before the step, kept short, shows under the command (`because`). On a marked step it is always shown; on other steps it shows when the pointer rests on the line. After the machine read something from outside (a web page, say), a marked step also says `after reading <what>`, by order and never by guessed cause.
3. A step that cannot be undone, such as `mkfs`, `dd` to a device, `wipefs`, `sgdisk -Z`, `git push --force` or an `rm` that `undo` cannot bring back, gets a red edge. On an installed computer `rm` of your files is not marked, because the restore points of home bring them back; `rm` of what [undo never puts back](../architecture/home-undo.md#what-is-never-put-back), of the whole home folder or of a folder it cannot read for certain still is.
4. The turn ends with the agent's reply, or `Updated the system and installed ffmpeg.` when there is none. `Undo` and `Details` stay on the line. A turn with a red step also shows `can’t be undone`, and `Details` ends with `One step here cannot be undone.`

   ![Installing docker with an amber edge over an open window](../screens/pill/11-docker-system-step.png)

   *A second scripted system step, `sudo sh -c 'echo installing docker; sleep 120'`, read as `Installing docker`.*

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| A dry run is read as an install | `pacman -S --print ffmpeg` is narrated as `Installing ffmpeg` and summarised as `Installed ffmpeg.` (with `-Syu` it reads `Updating the system and installing ffmpeg`): `_pkg_step` does not look at `--print` | `src/bombadil/narrate.py` (`_pkg_step`) |
| The install fails (no network, no such package) | `Details` shows the output and `│ failed (exit N)`. The closing line is the agent's reply, which names the failure. With no reply it falls back to `Updated the system and installed ffmpeg.` | `src/bombadil/narrate.py`, `src/bombadil/watch.py`, `shell/PillState.qml` |
| The agent runs `pacman -Sy` alone | Nothing stops it. The narrator reads it as `Refreshing the package lists`. The rule is in the system prompt only | `src/bombadil/providers.py` (`system_prompt`), `src/bombadil/narrate.py` |
| The agent runs a command the narrator has no words for | The line reads `Running <program>` or the agent's own description, still amber when `sudo` or a system path is involved | `src/bombadil/narrate.py` (`shell_step`) |
| A kernel upgrade | The agent is told to say that a restart is needed; the line shows its reply. The kernel and the initramfs live in the root's own `/boot`, so an undo after a kernel update takes the kernel back with its modules ([flow 13](#13-install-to-disk) says what happens to a restore point from before the kernel moved there) | `src/bombadil/providers.py`, [restore points](../architecture/restore-points.md) |

## 5. Stopping a turn

**The person wants** the machine to stop now, whatever it is doing, without breaking anything.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant S as procs.Stopper
    participant T as the turn's scope
    U->>P: Esc, Stop under the pointer, or Super+Escape
    P->>A: stop, with the turn when one of several is meant
    P->>P: the line reads Stopping
    A->>A: stopping is true, stopped line kept
    A->>S: stop(pid, unit)
    S->>T: SIGINT, wait 3 s
    S->>T: SIGTERM, wait 1 s, SIGKILL
    A-->>P: event turn_end, stopped, Stopped while installing docker.
```

The ways in: Esc in the pill, the `Stop` that the stone turns into under the pointer, the `×` on an `also` chip, the word `stop` (or `cancel`, `stop it`, `stop that`), Super+Escape (`bombadil stop`) and the setup chip `Cancel`. With several tasks running, the word and Super+Escape end every one and the `×` ends its own. Esc and the stone end the task on the line, or, when the line has only just changed to another (500 ms), the one that was there. With a finished task's words up over the line, the first Esc only puts them away ([several tasks](../design/several-tasks.md#stop)). A turn can be stopped from the moment Enter shows `On it`, before agentd has confirmed it ([the interaction model](README.md#the-stone-and-the-pills-states)). The keys are in [keys and timings](keys-and-timings.md#keys).

1. The line reads `Stopping` at once; `PillState.stop` sets it before agentd answers, and agentd then sends its own `Stopping` status.
2. agentd signals everything the turn started. Each turn runs in a systemd scope named `bombadil-turn-<agentd pid>-<turn>-<start time>`, so the stopper finds processes that daemonized or were reparented. SIGINT goes first, so the CLI saves its conversation and `sudo` passes the signal on; after 3 s the rest gets SIGTERM, and after one more second SIGKILL.
3. If pacman has begun to install, the line reads `Stopping after this package` and pacman finishes before anything else is stopped. (An update's own install runs outside the turn and is never signalled: [flow 35](#35-updating-the-computer).) pacman killed mid-package leaves files its database does not know, so the stopper freezes the rest of the turn with SIGSTOP, sends SIGINT to pacman alone, waits up to 900 s for it to finish the package and exit, and only then stops the rest. pacman and its hooks never get SIGTERM or SIGKILL. A lock file it leaves behind (`/var/lib/pacman/db.lck`) is removed once no pacman runs.
4. The line becomes `Stopped while installing docker.`, or `Stopped.` when no step had started. The stone shows its `stopped` face. `Undo` is not offered after a stop, because a stopped turn is not sticky, unless it was the last of tasks that ran together: that line keeps the `Undo` that takes all of them back. `Details` is offered when something changed. A task stopped while others run shows its line over theirs for a moment and stays as a `done` chip. In `Details` a command that Stop ended shows `│ stopped`, not `│ failed (exit N)`: `watch.STOP_CODES` holds the exit codes `-2`, `-15` and `-9` that SIGINT, SIGTERM and SIGKILL leave.

   ![Stopped while installing docker](../screens/pill/14-stopped.png)

   *The stopped line of the scripted run. The queued prompt's chip is gone and no button shows. The picture before it, `docs/screens/pill/13-stopping.png`, looks the same, so no picture shows the `Stopping` moment.*

5. An ask that was waiting starts if it now may ([flow 6](#6-asking-for-more-while-one-runs)), and the stopped line stays over it for a moment. A stopped task does not come back, and an ask that was to follow it with “then” is dropped: `I did not go on to “…”: “…” did not finish.`
6. Windows the turn opened are left alone, because they are the person's from then on: the browser panel (`--class=bombadil-browser`), the terminal (`--app-id=bombadil-terminal`), the details drawer (`--app-id=bombadil-details`), Files (`nautilus`) and apps (`bombadil-app run <name>`).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| Stop arrives while the restore point is being saved | The turn ends before the CLI starts, and the line reads `Stopped.` | `src/bombadil/agentd.py` (`turn`) |
| Stop arrives while the CLI is starting | The stopper runs as soon as the process exists | `src/bombadil/agentd.py` (`turn`, `_stop_proc`) |
| A command is ended by Stop | `Details` shows `│ stopped` under its step. `│ failed (exit N)` is for a command that failed by itself | `src/bombadil/watch.py` (`STOP_CODES`, `Renderer.one`) |
| Nothing is running | The word `stop` answers `Nothing is running.` Esc clears typed text, and with the field empty it puts the line, the picture and the drawer away | `src/bombadil/agentd.py` (`local`), `shell/shell.qml` |
| A sign-in is under way | Esc cancels it ([flow 2](#2-signing-in-to-a-provider-from-the-pill)) | `src/bombadil/agentd.py` (`stop`) |
| A step runs as root | The stopper signals root processes with `sudo -n kill` when there is no `sudo` above them to relay the signal | `src/bombadil/procs.py` (`_signal`) |
| pacman has not stopped after 900 s | It is left alone, never killed, and the rest of the turn is stopped; its lock is not removed while it runs | `src/bombadil/procs.py` (`Stopper.stop`) |
| The stopper itself fails | The error `stop: <reason>` appears, and the CLI is killed outright so the turn never keeps running | `src/bombadil/agentd.py` (`_stop_proc`) |
| agentd is gone | In the pill, `Not connected to the agent yet.` Super+Escape prints `agentd is not running (<reason>)` to standard error and exits 1, which a key bind does not show | `bin/bombadil` (`send`), `shell/PillState.qml` |

## 6. Asking for more while one runs

**The person wants** to ask for the next thing while the machine is busy, and not to wait for the first to be done.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    U->>P: type a second sentence, Enter
    P->>A: prompt
    A-->>P: queued, turn 2, to the sender
    alt it may start now
        A-->>P: event turn_start for turn 2
        P->>P: the line shows turn 2, turn 1 is an also chip
    else it has to wait
        A-->>P: event queued, turn 2, the prompt and why it waits
        P->>P: a grey chip with a cross
    end
    A-->>P: event turn_end for the task that ends first
    P->>P: its words over the line, then a done chip
    A-->>P: event turn_end for the last one, with together
    P->>P: the closing line, one Undo for both
```

1. While something runs, the pill still takes text. Enter sends the prompt, and if it may start at once agentd starts it beside what runs. The line goes to the newest task, unless another is at a red or amber step, and the others are chips marked `also`, between the line and the pill, each with a `×` that stops it. Up to three run at once (`tasks_at_once` in the config, at most eight). The task that holds the conversation goes on with it and the new one works from a copy ([several tasks](../design/several-tasks.md#the-conversation)).
2. An ask that may not start is kept in order as a grey chip that says why: `3 running`, `after “…”`, `after the update`, `next`, and, while the AI rests, when it runs (`06:24`, `Thu 09:00`, `paused`, [flow 14](#14-the-ai-resting)). A chip that only waits for a task has `run now`, which starts it beside that task. The `×` sends `unqueue`; agentd drops the prompt and sends `unqueued`, and the bar removes the chip at once without waiting for it.

   ![A next chip between the line and the pill](../screens/pill/12-queued-chip.png)

   *The scripted `tell me a joke` waiting behind the `Installing docker` step. The picture is from before asks could run beside each other; that ask would now start at once, and only one that has to wait shows a chip like this.*

3. Some asks wait whatever the room. An update and a routine run with nothing beside them, a `!` line and an ask nobody typed wait until nothing runs, one that begins “then” or “after that” waits for the tasks before it and runs only if they all worked, and a correction that only points (“actually…”, “make it blue”) waits for the task that was on the line. The whole list is in [what starts, and what waits](../design/several-tasks.md#what-starts-and-what-waits).
4. A task that ends while others run shows its closing words over the line for six seconds, never over a red step, and stays as a chip marked `done` that shows them again when pressed (at most three). The last one to end writes the closing line, with one `Undo` for all of them when any of them changed something.

Words the launcher knows are never queued: they are answered at once, also while a turn runs ([flow 11](#11-the-launcher-words-and-completing-with-tab)). `undo`, `restart` and `shutdown` stop what runs first and hold the queue until they are done ([flow 7](#7-undo) says when `undo` asks first).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The AI is not ready | Prompts queue the same way, with the setup line above them. When sign-in is cancelled they are dropped and their chips go; when it succeeds they run one after another, in order | `src/bombadil/agentd.py` (`handle`, `_drop_waiting`) |
| Stop is pressed on one task | That task stops and the others go on. What waits stays, and starts when it may; each chip needs its `×` | `src/bombadil/agentd.py` (`stop`, `_may_start`) |
| An ask began with “then” and a task before it did not work | The waiting ask is dropped and the line reads `I did not go on to “…”: “…” did not finish.` | `src/bombadil/agentd.py` (`_drop_needing`) |
| The new task finds it can only be done after another, or is about it | It hands itself back with the `later` tool, the line reads `I'll do that when “…” is done.`, and it runs again. It can do that once, and only before it changed anything | `src/bombadil/agentd.py`, `src/bombadil/mcp_server.py` |
| Two tasks want the browser | The first that uses it keeps it until it ends; the other is told | `src/bombadil/browserd/tools.py` |
| The login was lost in a turn | The prompt that found it lost goes back to the front of the queue once, with its chip, and runs after the sign-in | `src/bombadil/agentd.py` (`_signed_out_turn`) |
| agentd restarts | The queue is held in memory (`AgentD.pending`), so it is empty after a restart and the chips go with the first `status` | `src/bombadil/agentd.py`, `shell/PillState.qml` (`_setQueue`) |

## 7. Undo

**The person wants** to take back what the machine just did, to the system and to their files.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant L as Launcher
    participant R as sudo bombadil-rollback
    U->>P: tap Undo, or type undo
    P->>A: local undo, or prompt undo
    A->>A: hold the queue, stop what runs first
    A->>L: run the undo action
    L->>L: pick the line's restore point, or for the word the newest
    L->>L: if something else changed since, say what and wait to be asked again
    L->>R: swap @ for that snapshot at the next boot
    L->>L: put back the files the turn changed, from the pair of restore points of home
    L->>L: write undo.json with the boot id, and redo.json
    A-->>P: event local, Undone: notes.md is as it was before ... (with Redo)
```

1. A turn that changed something ends with `Undo` and `Details` on its line; of tasks that ran together, the last one does, and its `Undo` takes back all of them. The words `undo`, `undo that`, `undo it` and `undo the last change` do the same, at any time.
2. The line reads `Undoing the last change`, then the answer, which stays longer than most lines so that it can be read: `Undone: notes.md is as it was before “tidy my notes”. System files follow when you restart.`, or, for a turn that touched none of your files, `Undone. System files go back to before “install ffmpeg” when you restart. No file of yours needed putting back; projects and apps’ data are never put back.` A `Redo` button sits on the line, which is shown in full however long it is. The quoted words are the prompt in the restore point's description, and after tasks that ran together the answer ends with `The task that ran with it went back too.` The other sentences, for files left alone, are in [what you see](../architecture/home-undo.md#what-you-see).
3. Your files are back already. The system keeps running as it was. `bombadil-rollback N` makes snapshot `N` the root from the next boot on, and keeps the old root as `@.undone-<time>`. The word `restart` (`Restarting.`) applies it.
4. A second undo before a new turn goes one step further back: one turn, or all the tasks that ran together. `redo` (or the `Redo` button) takes the last undo back: the files, and, before the restart, the system; while something runs it does nothing but say `Redo waits until this turn ends (or say stop).`, or `the running tasks end` for several. An undo after more turns first puts back the files of those turns, one at a time; before the restart it then says `Already undone: when you restart, system files go back to before “…”, and that takes back everything since too.`, once, and the undo after that goes further back. What a turn made goes to your Trash, not away.

   ![Undo is off here, in red](../screens/pill/19-undo.png)

   *The answer where no restore points exist, which is the case in the scripted run. The line has a red edge.*

5. Undo takes back what it was offered for. Going back to a restore point also takes everything changed after it, so when anything else would go with it, the line says what and nothing is rolled back: `Going back to before “install ffmpeg” also takes back what a remote session was asked (“tidy up”). Say undo again to do it.` The same is said of packages, settings, files of `/usr/local` and `/opt` and Flatpak apps changed since, of a fix of Bombadil's own that went in since (`Bombadil's own fix “…”`) or was taken out since (`the removal of Bombadil's own fix “…”`, which going back puts in again), of packages that somebody else installed while the turn ran, of a remote session that was working then (`whatever a remote session changed while it ran`) and of tasks that ran at the same time (`what “why is my printer not showing up?” did at the same time`). A turn whose end was never noted (cut off by a crash or a power-off, or from before Bombadil noted ends) always asks: `“install ffmpeg” has no record of when it ended, so going back takes everything changed since it began.` The line keeps an `Undo` button, and the word or the button again does it. Right after a turn that ran alone, with nothing else at work, `undo` happens at once. A button for an earlier turn that another turn here has followed does nothing and names that turn ([what it says first](../architecture/restore-points.md#what-undo-goes-back-to-and-what-it-says-first)).

6. Restore points are pruned. The installer sets snapper's `root` config to `NUMBER_CLEANUP=yes` and `NUMBER_LIMIT=30` with no hourly points, and enables `snapper-cleanup.timer`, so an installed system keeps at most 30 numbered restore points of the system (and 60 of the home folder, two for each turn or for each run of tasks together) once the timer has run; more can exist between two runs, and the smoke checks the settings and the enabled timer, not a deletion ([flow 13](#13-install-to-disk), [restore points](../architecture/restore-points.md#retention-and-pruning)). Undo can go back only as far as snapper keeps, about 30 restore points, each one turn or one run of tasks together.

If one task runs, alone since it began, undo ends it first, unless going back would take something else too (step 5 above): then it says what and stops nothing until it is asked again. When more than one task has run together and any still runs (one that only put itself off does not count), the first `undo` stops nothing and says `“…” and “…” are still working. Undo stops that and takes back everything done by the tasks that ran together. Say undo again to do it.` The second one stops them and takes it all back ([several tasks](../design/several-tasks.md#restore-points-and-undo)); when more than ten minutes have passed, it is told again first. While an undo runs, no queued turn starts, so it cannot take the restore point the undo needs. A sentence such as `please undo that` is not a launcher word: it goes to the agent, whose `rollback` tool takes the last turn's restore point and skips the one of its own turn (`BOMBADIL_TURN_SNAPSHOT`). In a task that shares its restore point with others the tool is refused: only the person's own `undo` takes them back, all together. Files under the home folder, apps' own code included, go back at once ([undo for your own files](../architecture/home-undo.md)); apps' data does not. Striking the changed files out one by one as they go back is Designed ([How Bombadil should feel, build these first](../design/ux-brief.md#build-these-first), piece 3).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The live image | In red: `Undo starts once Bombadil is installed. The live system keeps no restore points.` The `Undo` button still shows on a changed turn, and a tap on it gives this line | `src/bombadil/launcher.py` (`_undo`) |
| Installed, but snapper or its `root` config is missing, or `snapshots = false` | In red: `Undo is off here: this system keeps no restore points.` | `src/bombadil/launcher.py` (`_undo`), `src/bombadil/snapshots.py` (`available`) |
| No turn left to undo | `Nothing to undo yet.` in red. It also answers when the older restore points have been pruned | `src/bombadil/launcher.py` (`_undo`) |
| `sudo bombadil-rollback` fails | `Could not undo: <last line of its error>`, for example `no snapshot 7` | `src/bombadil/launcher.py` (`run`, `_reason`), `packaging/bombadil/root/usr/bin/bombadil-rollback` |
| The turn was stopped | No `Undo` button, because a stopped turn is not sticky, unless it was the last of tasks that ran together. The word `undo` still works | `shell/PillState.qml` (`turn_end`), `shell/StatusLine.qml` |
| You changed a file after the turn did | It stays as you left it: `Left notes.md alone: changed since.` | `src/bombadil/homefiles.py` |
| A program has a file open | The rest goes back and the sentence says what to do: `Close the program and say undo again for the rest. Left books.db alone: a program has it open.` The second `undo` puts that file back and goes no further | `src/bombadil/homefiles.py`, `src/bombadil/launcher.py` |
| A coding session's turn, or a turn before this was installed | The older answer, `Your home folder and apps stay as they are.` | `src/bombadil/launcher.py` (`_undone`) |
| `bombadil undo` or `bombadil redo` in a terminal | They do what the words do, print the same sentence and exit 1 when they could not | `bin/bombadil`, `src/bombadil/launcher.py` |
| A prompt from a remote session | Before each prompt a restore point `turn: remote: <the start of the prompt>` is taken and a new undo history starts. The word `undo` then says that the newest point is a remote session's, not something asked here, and asked again takes back what that session did to the system, one prompt at a time; the button on an earlier line names that line's point and says what a remote session was asked since; its files stay, since no restore points of home are taken for it ([flow 25](#25-steering-the-computer-from-a-phone)). `bombadil snapshot [words]` by hand takes one named `turn: <words>` (`turn: by hand` with none) and never fails | `bin/bombadil` (`snapshot`), `src/bombadil/snapshots.py` (`label_from_hook`) |
| After an undo and a restart | The restore points of the turns that were taken back remain, so the next undo can pick one of them; see [restore points](../architecture/restore-points.md) | `src/bombadil/launcher.py` (`_undo`) |
| After the restart | A new conversation. agentd keeps the conversation id in `agentd-state.json` under the runtime directory, which survives an agentd restart but not the reboot that applies the undo. The chosen model and effort are in `config.toml` and stay | `src/bombadil/agentd.py` (`_load_state`, `_save_state`) |

## 8. Building an app and opening it

**The person wants** a small tool for a job, as a real window they can use again.

```mermaid
sequenceDiagram
    actor U as person
    participant C as provider CLI
    participant M as create_app in os-mcp
    participant H as Hyprland
    participant K as bombadil-app check
    U->>C: make me a password manager
    C->>M: create_app with title and qml
    M->>M: write ~/Apps/password-manager/
    M->>H: placement.show, the window slides in
    M->>K: check offscreen, 40 s limit, screenshot
    K-->>M: ok, errors, warnings, console, image
    M-->>C: report text and the screenshot
    C-->>U: the reply on the closing line
```

1. The line reads `On it`, then follows the `create_app` call as it streams: `Building an app`, `Building Passwords`, `Building Passwords, 2 lines`, up to `Building Passwords, 12 lines`.

   ![Building Passwords, 12 lines](../screens/pill/05-building-passwords.png)

   *The line while the scripted `create_app` call streams its QML.*

2. The app is written to `~/Apps/<name>/`, where the name is the title in kebab-case (`Password Manager` becomes `password-manager`). The window slides in from its own special workspace, `special:app-<name>`, floating, centred or a little higher so that it ends above the line ([where an app window goes](../architecture/app-kit.md#where-an-app-window-goes)), before the check has finished. A chip for the app appears above the pill: a click slides the window in or out, and `×` runs `bombadil-app close <name>`.
3. The check loads the app offscreen and gives the agent the errors with file and line, the warnings, the console output and a screenshot. The agent looks at the picture and calls `create_app` again with the complete files if something is off. An app that is already running reloads in place and keeps its saved state.
4. The turn ends with the agent's reply and `Undo` and `Details`.

   ![A Passwords window with the finished line over its foot](../screens/pill/06-passwords-made.png)

   *The scripted app, with sample entries for `alex`, and the closing line over the window's foot.*

5. Later, `passwords` or `open passwords` brings the window back (`Opened Passwords.`), `close passwords` quits it (`Closed Passwords.`) and `hide passwords` puts it away (`Put Passwords away.`). Inside the window Esc hides the app and Ctrl+W closes it. Tab completes the name ([flow 11](#11-the-launcher-words-and-completing-with-tab)).

   ![Opened Passwords](../screens/pill/10-passwords-opened.png)

   *The window back in the middle of the screen after the word `passwords`.*

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The check fails | The agent is told `<name>: check FAILED. The files are written; a running app keeps its last good version with a red banner (or shows the error list if it never loaded)` and fixes each error. A running app shows a red banner `Reload failed` that opens to the error; an app that never loaded shows `<title> could not load` with the errors | `src/bombadil/appkit/tools.py` (`report`), `src/bombadil/appkit/runtime.py` (`ERROR_VIEW`), `share/qml/Bombadil/AppWindow.qml` |
| The check does not finish in 40 s | The agent is told `the check did not finish in 40 s` and suggests an endless loop; the turn goes on | `src/bombadil/appkit/tools.py` (`run_check`, `CHECK_TIMEOUT`) |
| The title cannot become a name | The agent gets `cannot make an app name from '<title>'` and tries another | `src/bombadil/apps.py` (`slug`, `NAME_RE`) |
| The window cannot be shown | The agent gets `could not show it: <reason>`; the files are written and the check still runs | `src/bombadil/appkit/tools.py` (`create_app`) |
| The window opens late | The tool reports `started <name>; it slides in when its window opens` and the card appears when the app has mapped | `src/bombadil/appkit/placement.py` (`show`) |
| The person says `undo` | The app's files go back with the rest of what the turn changed, so an app the turn made goes to the Trash, and system files go back at the next restart. The `data/` of an app is never put back | `src/bombadil/launcher.py` (`_undo`), `src/bombadil/homefiles.py` |
| `close passwords` and the app will not quit in 3 s | It is killed and the person's line is `Closed Passwords.`: `Launcher._app` counts `was killed` as done. The words `unsaved changes are lost` are in what `placement.close` returns, which only the agent's `close_app` tool sees. When it cannot be killed the line says `Could not close Passwords: …` | `src/bombadil/appkit/placement.py` (`close`), `src/bombadil/launcher.py` (`_app`) |
| The app is not on screen when asked to hide | `Passwords is not on screen.` | `src/bombadil/appkit/placement.py` (`hide`), `src/bombadil/launcher.py` (`_app`) |

## 9. The browser panel and a link from the terminal

**The person wants** to see a web page without leaving the desktop, and to have every link, from anywhere, open in the same place.

```mermaid
sequenceDiagram
    actor U as person
    participant T as a terminal or an app
    participant B as bombadil-browser
    participant A as agentd
    participant W as Chromium panel
    participant H as Hyprland
    U->>T: open a link
    T->>B: xdg-open or BROWSER with the URL
    B->>A: open_url over the socket
    A->>W: PUT /json/new on port 9222
    A->>H: show special:browser
    H-->>U: the panel slides in over the desk
```

The ways in: a link handed to `xdg-open` (`bombadil-browser.desktop` is the default handler for `http`, `https` and HTML), `$BROWSER` for every turn and for the sign-in, the agent's `show_panel` tool, a click on a picture box that names a page, Super+B ([keys](keys-and-timings.md#hyprland-binds)), and the words `browser`, `web browser`, `web`, `chrome`, `chromium`, `internet` and `google`. Whether the terminal hands a link to `xdg-open` is the terminal's own setting; this repository sets none for it.

1. `bin/bombadil-browser` repairs the argument (`example.com` becomes `https://example.com`, `localhost` becomes `http://localhost`, a path that exists becomes a `file://` address) and tells agentd.
2. agentd opens the address as a new tab through Chromium's debugging port (9222) and slides the panel in by showing `special:browser`. When Chromium is not running it starts it with that one page, in its own profile (`--user-data-dir` under the data directory, class `bombadil-browser`).

   ![The browser panel over the desk](../screens/first-boot/browser-panel.png)

   *The panel over the desk, on a search page, with the pill below it.*

3. The panel is a special workspace on top of the desk. Super+B, or the words `hide the browser`, `close the browser` and `put away the browser`, slide it back (`Put the browser away.`). The word `browser` or `open the browser` slides it in (`Opened the browser.`, or `Opened the browser, it is still starting.`). Stop leaves the browser alone ([flow 5](#5-stopping-a-turn)). A panel the machine opened to work in shows it with an orange frame round the page ([flow 38](#38-the-machine-works-in-the-browser-and-the-person-takes-the-wheel)); putting the panel away then takes the browser from the machine.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The address is not `http`, `https` or `file` | A red line: `Not opening '<address>': only web pages and files open here.` | `src/bombadil/agentd.py` (`open_url`) |
| agentd is not running | `bombadil-browser` opens the panel itself, through `browser.open_url` | `bin/bombadil-browser` |
| Chromium is not installed | A line `Could not open the link: chromium is not installed`. Without agentd, `bombadil-browser` prints `bombadil-browser: chromium is not installed` on standard error and exits 1 | `src/bombadil/browser.py` (`open_url`), `src/bombadil/agentd.py` (`open_url`), `bin/bombadil-browser` |
| A picture box names a page and it will not open | `Could not open the page: <reason>.` This route calls `browser.open_url` directly and not agentd's `open_url` | `src/bombadil/launcher.py` (`open_thing`) |
| Chromium is starting and does not answer in 20 s | `Could not open the link: the browser is still starting` | `src/bombadil/browser.py` (`open_url`) |
| The browser is up but will not open the page | `Could not open the link: the browser would not open the page` | `src/bombadil/browser.py` (`_new_tab`, `open_url`) |
| Chromium exits as it starts | `Could not open the link: the browser closed as it started` | `src/bombadil/browser.py` (`open_url`) |
| The panel cannot slide in | The page is open and nothing is said on screen; the message `browser: could not slide the panel in` goes to standard error. Super+B shows the panel | `src/bombadil/browser.py` (`open_url`) |
| The link is the sign-in page of the provider being signed in | It becomes the sign-in's own page, with the sign-in's chips ([flow 2](#2-signing-in-to-a-provider-from-the-pill)) | `src/bombadil/agentd.py` (`open_url`), `src/bombadil/signin.py` (`browser_url`) |

## 10. Opening the details drawer

**The person wants** to see exactly what the machine ran, in order, with its output.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant L as Launcher
    participant D as foot drawer
    U->>P: click Details
    P->>P: hand the keyboard back
    P->>A: details, turn n
    A->>L: details, bombadil watch with the turn's log
    L->>D: foot --app-id=bombadil-details --title=Details
    L->>D: wait for the window, focus it
    D-->>U: special:details slides in
    U->>D: Esc, or any key
```

The ways in: the `Details` button and a tap on the line while a turn runs (on a finished line they open the [reading panel](#40-reading-a-long-answer), unless a full-screen window covers it), a click on a picture box that names a turn (the other boxes open a service, a package, a folder or a text file in the same drawer, or a page in the browser panel), the words `history` (or `rewind`) and `wifi`, the words that list the coding sessions (`sessions`, `coding sessions`, `list sessions`: `Opened the list of coding sessions.`, `bombadil dev list`) and a click on the red dot of a coding session that stopped (`Opened the last screen of <title>.`, `bombadil dev why <key>`; [flow 17](#17-coding-sessions)). A second click on `Details` for the same turn closes the drawer.

1. The pill gives the keyboard back, because the drawer must take it, and sends `details` with the turn's number. agentd starts `foot --app-id=bombadil-details --title=Details` running `bombadil watch --file <the turn's log>`, adds `--follow` when the turn is still running, and waits for the window to open so that it can focus it.
2. The drawer slides in on `special:details` with the keyboard in it. It lists the prompt and the time, `restore point N`, each step as `▸ Installing docker` with `[system]` or `[cannot be undone]`, the exact command after `$`, the agent's reason after `why:`, the output after `│`, `│ failed (exit N)` or `│ stopped`, errors after `!`, and the closing line with its seconds. A turn that read things lists what was yours and what came from outside.

   ![The details drawer over the desk](../screens/pill/20-details.png)

   *The scripted `set up docker` turn in the drawer. The picture's last line is `Press any key to close.`; `src/bombadil/watch.py` says `Press Esc to close.` as of 2026-11-08, and any key still closes.*

3. Any key closes a turn's details, the history, the list of coding sessions and the last screen of a session that stopped, also while a running turn is followed; `Esc` or `q` closes the other views ([keys](keys-and-timings.md#in-the-details-drawer)). Esc in the pill with nothing to stop or clear closes it too (`close_details`), and the same Esc puts the line away and gives the keyboard back.

   ![The drawer open with the keyboard in it](../screens/vm-fixes/drawer-open-with-keyboard.png)

   *The drawer in a virtual machine, with `Press Esc to close.` at the bottom. The stopped `sleep 300` in it reads `failed (exit -2)`: the picture was taken before the `│ stopped` word, which `src/bombadil/watch.py` prints, as of 2026-11-08, for a command that Stop ended.*

4. `history` fills the drawer with `bombadil history`: the turns by day, with the time, the prompt, the summary and `(restore point N)`, and between them, as dim lines, the launcher's words, a coding session that ended and what Noticed changed; a boot row, which only marks a hello, is not an entry, and with nothing to show it reads `Nothing to go back to yet. Undo starts after the first change.` (`Nothing to go back to yet. Undo starts once Bombadil is installed.` on the live image); the line says `Opened the history.` `wifi` runs `nmtui connect` in the same drawer (`Opened Wi-Fi.`). The words for the coding sessions fill it with `bombadil dev list`: a line for each session with its name, its tool, what it is doing and for how long, and under it the question it asked or the line it finished with; with none it prints `No coding sessions. Say “claude <project>” to start one.`

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| `foot` is not installed | `Could not show the details: foot is not installed` | `src/bombadil/launcher.py` (`details`), `src/bombadil/agentd.py` (`details`) |
| The drawer's program ends before its window shows | Nothing is said: `Launcher.details` returns `failed`, and `AgentD.details` (the `Details` button), `history`, `wifi`, the words for the coding sessions and the click on a red dot do not read it. A click on a picture box that names a folder, a text file, a service or a package says `Could not open <what>.` | `src/bombadil/agentd.py` (`details`, `dev_action`), `src/bombadil/launcher.py` (`details`, `_view`, `_sessions`) |
| No turn has run | The drawer prints `No turns yet.` and waits for a key | `src/bombadil/watch.py` (`show`) |
| The turn is not one of the last 50 | A click on a box that names that turn answers `The details of turn N are not kept.` | `src/bombadil/agentd.py` (`open_thing`, `turn_logs`) |
| The person presses Esc in the pill while a turn runs, or with text typed | Esc stops the task on the line, or clears the text, and leaves the drawer open. The drawer closes on an Esc with the field empty and nothing to stop | `shell/shell.qml`, `src/bombadil/launcher.py` (`close_details`) |
| agentd is not there | `Not connected to the agent yet.` and the drawer does not open | `shell/PillState.qml` (`details`, `_offline`) |
| A box names a path that is gone | `<name> is not there.` | `src/bombadil/launcher.py` (`open_thing`) |
| The last screen of a session that stopped is gone from disk | The drawer prints `No last screen was kept for that session.` and waits for a key. agentd opens it only for a session that has a kept screen, so a red dot without one does nothing when clicked ([flow 17](#17-coding-sessions)) | `bin/bombadil` (`dev_command`), `src/bombadil/agentd.py` (`dev_action`) |

## 11. The launcher words and completing with Tab

**The person wants** to open and close things by name, and to ask the machine plain questions about itself, instantly and without waiting for a model.

```mermaid
flowchart TD
    T["typed text"] --> B{"starts with !"}
    B -->|yes| S["shell command, no model"]
    B -->|no| M{"Launcher.match: an exact word"}
    M -->|yes| L["local action, answered at once"]
    M -->|no| Q["a turn for the agent"]
    L --> E["event local: start, then done"]
```

`Launcher.match` in `src/bombadil/launcher.py` decides, and it is exact: the line must be a whole word or phrase, after trimming signs and folding case. The words, the order in which `match` tries them and the answer to each are in [the launcher words](keys-and-timings.md#the-launcher-words); this flow does not repeat them. In short: `why` while a turn runs, a picture phrase (`this computer` and `will my wifi work` among them, [flow 32](#32-asking-what-works-on-this-computer)), a widget question (`how's the machine`), a sign-in word, a provider verb (`use codex`), `pause` or `resume` with an AI, a core command, `pause`, `resume`, `stop` and the like with the name of something in the Autopilot list ([flow 28](#28-tell-me-when-it-is-done)), a coding-session word (`claude|codex|shell <project> [role]`, a project's name, a session's role, `end <name>`, `what's running`; never a word that is a model, brain, Tips, Autopilot, Mail, Noticed or panel word, or one of messages, connections and the day, [flow 17](#17-coding-sessions)), `use opus` or `use sonnet`, the brain's words (`brain`, `why is this here`), the Tips words (`tips`, `help`, `what can you do`; [flow 24](#24-the-tips-card-and-the-tips-app)), the words of Autopilot (`autopilot`, `what are you watching`, `my reminders`; [flow 28](#28-tell-me-when-it-is-done)), the words of messages, connections and the day (`slack`, `messages`, `unread`, `what did i miss`, `connections`, `connect slack`, `today`, `connect calendar`; [flow 20](#20-a-message-a-reply-and-the-press), [flow 21](#21-connecting-a-service), [flow 26](#26-the-day-and-joining-a-call), [flow 27](#27-connecting-a-calendar)), then, for each form of verb, the mail words, an app, a panel, a utility (`wifi`, `bluetooth`, `sound`, `brighter`, `power saver`, `set a password`, `remote`, `install` and the rest) and `noticed`, then a desk widget with a verb (`show machine`, `hide watching`, `keep machine`), and last a word the person made from an offer (`my passwords`; [flow 29](#29-from-a-repeat-to-a-word)), in that order. Anything else goes to the agent as a turn, except `send it`, which agentd answers itself only while a draft, or a reply or a ticket on a card, waits ([flow 15](#15-mail), [flow 20](#20-a-message-a-reply-and-the-press)), and a text with a calendar's private link in it, which connects that calendar and is kept from the model ([flow 27](#27-connecting-a-calendar)). A text in another script, or with signs in it, matches only as an app's own title.

A line that starts with `!` is never a launcher word: it runs as a shell command in a turn of its own, with no model, and its output is the closing line.

1. The person types `pass`. The rest of a name that Tab would complete, `words`, appears after it in a dimmer grey. Tab takes it. Completion starts after a couple of characters, tries apps first (Mail among them), then projects and coding sessions, then panels, widgets and commands, and last `Messages`, `Connections`, `Today` and `Noticed`, and never offers `restart`, `shutdown`, `lock`, `sleep`, `stop`, the words that change the volume, the brightness or the power, the ones that turn a radio on, `set a password`, `new recovery key`, or the questions `why` and `why is this here` (`NO_COMPLETE` in `src/bombadil/launcher.py`), so a stray Tab cannot land on them. With nothing typed there is nothing to complete. Tab then goes to the rows of a list card that is up, a day's orange `Join` first ([flow 26](#26-the-day-and-joining-a-call)), with no such card to the buttons of the notice on the line, and with neither to the next coding session that waits for the person ([flow 17](#17-coding-sessions); `Keys.onTabPressed` in `shell/shell.qml`, `focusFrom` in `shell/CardHost.qml`, `focusNotice` in `shell/StatusLine.qml`, `DevState.next`).

   ![pass typed with words in a dimmer grey](../screens/pill/08-tab-ghost.png)

   *`pass` in the field with the ghost of `words`.*

2. When the text is an exact word, a small `↵ Passwords` appears at the right end of the pill. It tells the person Enter will open it and no model will be asked. A project or a session word shows the same hint with its title: `↵ Spike` for a project, `↵ Claude on Spike` for `claude spike`.

   ![passwords typed with an enter hint](../screens/pill/09-exact-hint.png)

   *`passwords` in full, with `↵ Passwords` before the clock.*

3. Enter shows `Opening Passwords` at once, then `Opened Passwords.` for a few seconds. In the scripted run the answer needed no model call (`docs/screens/pill/checks.log`).
4. `!uname -sr` shows the command's output as a single line. A `!` line also gets a restore point where snapper is configured, and it runs while the AI is not ready.

   ![A one-line answer from a shell command](../screens/pill/17-bang-command.png)

   *The output of a scripted `!` command: the kernel's name and release.*

5. `volume up` (or `louder`), `volume down` (or `quieter`), `mute` and `unmute` are utilities. `Launcher` runs `wpctl` on the default sound output, 5% a step and never past 100% (`VOLUME_STEP`), and the line reads the level, for example `Volume 55%.` (`Volume 55%, muted.` after `mute`). `brighter` and `dimmer` do the same for the light of the screen (`Brightness 60%.`), and `power saver`, `balanced` and `full power` set how the computer spends its battery (`The power is set to power saver.`). `battery` says the charge, how long it lasts and that setting.
6. `use fable`, `use opus`, `use sonnet`, `use haiku` (also `switch to ...`, `use claude ...`, `opus please` and `back to sonnet`) choose the Claude model, and `effort high` and the like how hard it thinks (`launcher.MODEL_WORDS`, `EFFORT_WORDS`). agentd answers them itself, with no turn (`AgentD.pick`): `Using Opus from the next message. Say "use sonnet" to go back.` or `High effort from the next message. Say "effort default" to go back.` The turn that is running finishes on what it started with. The choice is written to `config.toml`, so a reboot keeps it, and each turn's log row records the model (and the effort, when one was chosen). Claude turns start on Sonnet (`config.DEFAULT_MODELS`) unless the person or the config file names another model. `model` (or a click on the name beside the clock) opens the AI card with both as rows of choices, also while a turn runs.
7. `voice` (also `open voice` and `show voice`) opens the name card with the saved name and voice filled in ([flow 19](#19-the-name-card-and-the-greeting)). agentd answers it itself, with no turn (`Voice.word`): the line reads `Opening the voice card`, then `Opened the voice card.`; with no bar to show it, `No bar is open to show the voice card.`
8. `tips` (also `the tips`, `show tips`, `open tips`, `what can you do`, `what can I ask` and `help`) opens the Tips app: `Opening Tips`, then `Opened Tips.` ([flow 24](#24-the-tips-card-and-the-tips-app)). `remote` (also `remote control`, `start remote control`, `remote session` and `start a remote session`) starts remote control: `Starting remote control`, then what it answers, which can take up to 25 s ([flow 25](#25-steering-the-computer-from-a-phone)). `install` (also `install bombadil`, `install on this computer`, `install to disk` and `install this`) opens the installer in the details drawer on the USB stick: `Opening the installer`, then `Opened the installer.` ([flow 13](#13-install-to-disk)).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| `restart?`, `shutdown?`, `sleep?`, `lock?`, `brighter?`, `balanced?`, `turn wi-fi on?`, `set a password?`, `desk?`, `widgets?`, `show machine?` or `keep machine?` | The text goes to the agent as a question; the launcher does not act on it | `src/bombadil/launcher.py` (`match`), `shell/PillState.qml` (`exact`) |
| An action fails | A red line such as `Could not open Passwords: <reason>` | `src/bombadil/launcher.py` (`run`, `failed`) |
| `volume up` with no PipeWire, or no sound output | A red line: `Sound settings need PipeWire, which is not running.` or `Could not change the volume: no sound output found.` | `src/bombadil/launcher.py` (`_volume`) |
| `use opus` or `effort high` while the machine is set to Codex | A red line: `Opus is a Claude model; this machine is set to use Codex.` (or `Effort is a Claude setting; ...`). Nothing changes | `src/bombadil/agentd.py` (`pick`) |
| An app has the name of a utility (`Sound`) | The app wins, because apps and panels are tried before utilities | `src/bombadil/launcher.py` (`match`) |
| `restart` or `shutdown` typed in full | They run at once, with no question: `Restarting.`, `Shutting down.` Once `persona.toml` exists `shutdown` says goodbye in the saved voice instead (`See you, Alex.`, `Good night, Alex.`; Plain and Quiet keep `Shutting down.`, [flow 19](#19-the-name-card-and-the-greeting)). `restart` keeps its own words in every voice | `src/bombadil/launcher.py` (`_restart`, `_shutdown`), `src/bombadil/agentd.py` (`_local`), `src/bombadil/voice.py` (`goodbye`) |
| `lock` and there is no password | In red: `Set a password first: type "set a password".` Nothing locks ([flow 30](#30-locking-the-screen-and-coming-back)) | `src/bombadil/launcher.py` (`_lock`), `bombadil-lock` |
| `brighter` on a computer whose screen has no light of its own to set | In red: `This screen has no brightness control here.` | `src/bombadil/launcher.py` (`_brighten`) |
| `full power` on a computer that has no such setting | In red: `This computer has no full power setting.` | `src/bombadil/launcher.py` (`_power`) |
| An app was just made, or a project folder or a session appeared | Its name completes a few seconds later: agentd looks at `~/Apps`, the project folders and the session names every 3 s and sends a new `entries` message when they changed | `src/bombadil/agentd.py` (`_watch_apps`) |
| agentd is not there | Tab still completes from the last `entries` message. Enter shows `Not connected to the agent yet.` | `shell/PillState.qml` (`completion`, `submit`) |
| A panel's app is still starting | `Opened the browser, it is still starting.` | `src/bombadil/launcher.py` (`_panel`), `src/bombadil/hypr.py` (`panel`) |
| `install` on an installed computer | In red: `Bombadil is already installed on this computer.` Nothing opens | `src/bombadil/launcher.py` (`_install`, `_live`) |
| `remote` and Claude Code or `tmux` is missing, or it is not signed in | In red, the reason in plain words (`Claude Code is not installed on this computer.`, `tmux is not installed, and remote control needs it.`, the sign-in sentence); [flow 25](#25-steering-the-computer-from-a-phone) has the others | `src/bombadil/launcher.py` (`_remote`), `src/bombadil/remote.py` (`start`) |
| `bring up tips`, `help me write a poem` or `what can you do about my disk` | Not Tips words: they go to the agent. Only the whole words open the app, and an app of the person's called Tips cannot take them (`apps.create` refuses the name) | `src/bombadil/launcher.py` (`match`, `TIPS_COMMANDS`), `src/bombadil/apps.py` (`RESERVED`) |

## 12. The desk being asked for

**The person wants** a card beside the pill shown or put away, or every card folded, in their own words.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant D as Desk
    participant M as os-mcp desk tool
    participant K as the desk in the bar
    U->>P: hide machine
    P->>A: prompt
    A->>D: Launcher._widget, apply hide machine
    D-->>A: Put Machine away. desk.toml saved
    A-->>P: event local, then a desk message
    U->>P: put watching on the right
    P->>A: prompt, not an exact word
    A->>M: the agent calls desk, move, watching, right
    M->>A: desk-tool with the turn number
    A->>D: apply move, only if asked_for_desk
    U->>K: drag a card by its title to the right rail
    K->>A: desk move, widget, rail, rank
    A->>D: apply move
    D-->>A: Moved Watching to the right rail. desk.toml saved
    A-->>K: desk message with order, rails and stripped
```

There are three ways. The exact words (`desk`, `show machine`, `hide watching`, `put watching away`) go through `Launcher` straight to `Desk.apply`, with no model. A sentence that is not an exact word goes to the agent, which may call its `desk` tool; agentd lets that call through only when the person's own typed words for that turn ask for the desk (`asked_for_desk` in `src/bombadil/desk.py`: the word `desk` or `widget`, or a verb such as `show`, `hide`, `put`, `move`, `fold` or `unfold` followed at once by a widget's name). The third is the pointer: a card can be dragged to another place or into the row beside the pill (steps 5 and 6), which sends a `desk` message to agentd, and agentd does what the words do (`Desk.apply`). The words `keep machine` and `widgets` and the Widgets card, which say whether a widget stays on the desk at rest, are [flow 22](#22-keeping-a-widget-on-the-desk-and-the-widgets-card).

1. `desk` folds every card to a strip beside the pill (`Folded the desk.`) and says the same word again to unfold it (`Unfolded the desk.`).
2. `hide machine` answers `Put Machine away.` (on a Machine that is kept it first only stops keeping it, [flow 22](#22-keeping-a-widget-on-the-desk-and-the-widgets-card)) and `show watching` answers `Put Watching on the desk.` after it was put away, or `Watching is already on the desk.` `show machine` is also a question: it answers `Here is the machine.` (with ` It is back on the desk.` when it had been put away) and raises the Machine card for 30 s even when nothing is wrong (`vitals.ASK_FOR`, `Desk.on_ask`, `AgentD._desk_asked`, which hands `machine` to `_vitals_asked` and `away` to `_away_asked`); so does `how's the machine` (`launcher.WIDGET_QUESTIONS`). `show away` is a question too and always raises its card ([flow 18](#18-away)). Otherwise a card appears only when its widget has something to say. On `main` the cards with a feed are `Now` (a plan of two steps or more, or a step that touches the system), `Watching` (while agentd lists a job), `Machine` (agentd samples the machine, `src/bombadil/vitals.py`, and sends the `machine` message: a calm machine has no card unless the person keeps it, and a line near its limit or the question brings it), `Needs you` (agentd's `dev` message: two coding sessions that wait make the card, one is only the line in the pill and the stone's knock, [flow 17](#17-coding-sessions)) and `Away` (agentd's `away` message, raised by `show away` until it is seen) and `Tips` (agentd's `tips` message: the card of a new person's first week, or the one the person keeps, [flow 24](#24-the-tips-card-and-the-tips-app); `show tips` is not a desk word, it opens the Tips app). `Alive` has neither a card nor a feed.
3. `hide needs` answers `Needs you cannot be hidden.`

   ![The desk's rails over the wallpaper](../screens/boot-and-wallpaper/headless-desk-rails-over-the-wallpaper.png)

   *A headless desk test. `Watching` on the left, the red-edged answer `Needs you cannot be hidden.` above the pill, and `Needs you` on the right. The test's driver injects the `jobs` and `dev` messages that fill the two cards (`tests/desktop/driver.py`).*

4. A sentence such as `put watching on the right` reaches the agent. Its `desk` tool sends `desk-tool` with the turn number to agentd, which checks that the turn is the running one and the person asked, then applies the move and answers `Moved Watching to the right rail.`
5. A card can be dragged. The person takes it by its title (the first 50 px of the card, the title and the line under it: the rows below start no drag, so a button or a `×` stays one) or takes a strip beside the pill, and lets go over a rail or in the row beside the pill (the bottom of the screen, as tall as the bar's zone: 64 px, plus the apps' chips row and the coding sessions' chips row while they show, `DeskState.rowZone`). `shell/DeskDrag.qml`, a left-button `DragHandler` in `shell/DeskRail.qml` and `shell/DeskStrips.qml`, reports the pointer's screen position to `DeskState.dragStart`, `dragMove` and `dragEnd`; a tap, or a slide under the drag threshold, stays a tap. While the card is in hand a 3 px line across a rail marks the gap it would take and, over the row, the card's chip shows beside the strips as an outlined ghost. A drop on a rail sends `desk` `move` with the rail and a rank, and a card dropped in the row sends `desk` `fold` with its widget. The shell moves nothing itself: the card it was taken from stays dimmed until agentd's `desk` message arrives, or for 500 ms (`settleMs`). The targets and the cases where a drag ends by itself are in [the desk](../architecture/desk.md#dragging-cards-and-folding-by-hand).
6. `fold` with a widget folds that one card to its strip by hand (`Folded Watching to its strip.`); the word `desk` is a `fold` with no widget, which agentd turns into `toggle`. A hand-folded widget stays a strip whatever the room and has no slot in its rail. It is kept as `stripped = [...]` in `desk.toml` and sent in every `desk` message. A `move` (a drop on a rail, or the tool) or a `show` gives the card its place back, and so does `unfold` with the widget. The sentence is `Unfolded Watching.` when the unfold is all that happened; a `move` that changes a place answers `Moved Watching to the right rail.` agentd does not say a drag's result on the line: it notes `at the desk: <sentence>` for the agent's next turn and writes a `local` row to `turns.jsonl`. A sentence such as `fold watching into its strip` is not a launcher word; it reaches the agent, and its `desk` tool can `fold` and `unfold` a widget too.
7. The layout is kept in `desk.toml` in the state directory (`folded`, `hidden`, `kept`, `stripped`, `screen`, and each widget's rail and place), outside every restore point, so an undo never moves it.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The agent changes the desk in a turn that did not ask | Nothing changes. The agent is told `The person did not ask for the desk in this turn, so it stays as it is. Rearrange it only when they ask.` | `src/bombadil/agentd.py` (`_desk_tool`), `src/bombadil/desk.py` (`asked_for_desk`) |
| The turn is over or is being stopped | `That turn is over, so the desk stays as it is.` goes to the agent | `src/bombadil/agentd.py` (`_desk_tool`) |
| An unknown widget or operation | `There is no widget called 'x'. The widgets are Now, Watching, Alive, Needs you, Away, Machine and Tips.` or `The desk cannot <op>. …` | `src/bombadil/desk.py` (`Desk._apply`), `src/bombadil/agentd.py` |
| `desk?` or `show machine?` | A question: it goes to the agent and the desk does not change | `src/bombadil/launcher.py` (`match`) |
| `show away` or `show alive` | `show away` (or `show while you were away`) answers `Here is what happened while you were away.`, with ` It is back on the desk.` added when `Away` had been put away, and raises the card with its rows, or with the one row `Nothing happened` ([flow 18](#18-away)); `hide away` answers `Put Away away.` `show alive` answers `Put Alive on the desk.`, because `Alive` starts put away (`OPT_IN`), and no card appears, because nothing fills `Alive` | `shell/DeskState.qml` (`aliveModel`), `src/bombadil/desk.py` (`OPT_IN`, `ASKABLE`, `Desk._apply`), `src/bombadil/agentd.py` (`_desk_asked`, `_away_show`) |
| A drag is dropped where nothing can take it | Nothing is sent and the desk does not change: over a window or the stage (the middle of the screen), a card put back in its own place among the cards on show, a strip dropped in the row, or any drag while agentd is lost, or after a window or the room folded the card | `shell/DeskState.qml` (`_target`, `dragStart`, `dragCancel`) |
| Two coding sessions wait | The `Needs you` card shows on the right rail, a row for each (`<role> on <Project>`, what it asked or finished with, an `Open` button), and the stone knocks (a cue of 9.6 s, then it holds still amber and glowing and gives one beat of 1.6 s every five minutes while they wait; it knocks again when the stone has left the `needs` face and a need brings it back, and a second session that starts waiting while the stone is already in `needs` does not knock again). With one session waiting there is no card: the empty field says `<title>: <question>   ⇥` and the stone knocks the same way. `Needs you` cannot be hidden. Tab walks the sessions ([flow 17](#17-coding-sessions)) | `shell/DeskState.qml` (`_applyDev`, `_refreshNeeds`, `needsPresent`, `needsYou`), `src/bombadil/dev.py` (`attention`, `line`), `shell/shell.qml` (`placeholderText`), [desk](../architecture/desk.md) |
| A window covers a card, or the screen is narrow | The card folds to a strip, whatever the person asked ([the interaction model](README.md#the-surfaces)) | `shell/DeskState.qml` |
| `desk.toml` cannot be written | The change holds until agentd stops and is not saved, so a restart brings back the earlier layout. The reason goes to standard error | `src/bombadil/desk.py` (`save`) |

## 13. Install to disk

**The person wants** to keep this system on the computer, with undo, instead of running it from the USB stick, and to lock the disk with a password if they like.

On `main` this is a program that asks its own questions in a terminal. The install card in the pill (the disk drawn as a bar, one password and one red button) is Designed ([the installed OS](../architecture/installed-os.md), [Bombadil, installed](../design/installed-os-brief.md#build-these-first)). The card that shows the recovery key on the first start of the installed system is built ([flow 37](#37-the-recovery-key-once)). The program the install card will run (`bombadil-install --plan FILE`) and the checker of a plan (`src/bombadil/installplan.py`) are built.

```mermaid
sequenceDiagram
    actor U as person
    participant I as bombadil-install
    participant D as the disk
    participant C as arch-chroot
    U->>I: the word install, or sudo bombadil-install
    I-->>U: the disks, a password, a time zone, a name
    I-->>U: This ERASES everything on DISK
    U->>I: the disk's name
    I->>D: a 1 GiB ESP, LUKS2 with a password, btrfs with @, @home, @snapshots, @log, @pkg
    I->>D: cp -a of the system image, the kernel into @/boot
    I->>C: user, lingering, services, snapper, mkinitcpio, GRUB
    I->>D: copy the sign-in, the desk and what Tips has taught
    I->>C: NVIDIA's or Broadcom's driver from the stick, on a computer that needs it
    I-->>U: the recovery key, then Installed. Take out the USB stick, then Restart.
```

1. On the USB stick the person says `install` in the pill (also `install bombadil`, `install on this computer`, `install to disk` and `install this`). The line reads `Opening the installer`, the details drawer opens with `sudo bombadil-install` running in it, and the line then reads `Opened the installer.` The other way is to open a terminal (Super+Return) and run `sudo bombadil-install` with nothing after it: at a terminal that is the guided install. On an installed computer the word changes nothing and says in red `Bombadil is already installed on this computer.` ([flow 11](#11-the-launcher-words-and-completing-with-tab)).
2. The program prints `Bombadil installer` and `These are the disks in this computer:`, one line for each whole disk, for example `  1)  /dev/vda  64 GB QEMU HARDDISK: empty`. After the colon it says what is on the disk: `empty`, `2 partitions, not Bombadil`, `Windows is on it`, `Bombadil is on it` or `Bombadil is on it, encrypted`. A disk it will not use has no number and says why: `not offered, it is the USB stick Bombadil started from`, `...it is a Bombadil install image`, `...it is in use` (something on it is mounted) or `...it is smaller than 16 GB`. It asks `Which disk? (1-<n>) `; with one disk to pick, Enter is enough, and a bad answer says `Please type a number from 1 to <n>.` With no disk to pick it says `Error: There is no disk here that Bombadil can be put on.` and stops with exit status 1.
3. When Bombadil is already on the disk picked, it asks whether to replace the system and keep the person's files, or to erase the disk ([flow 23](#23-refresh-from-a-newer-image)). Erasing, and every disk with no Bombadil on it, goes on here.
4. The password. The program says `Choose a password for this computer. It opens the disk when the computer starts, and it unlocks the screen.` and `Use letters, numbers and ordinary symbols: the boot screen reads a US keyboard.` It asks `Password (empty for none): ` and then `Again: `, neither shown. A password with a character the boot screen cannot type is refused (`That password has characters the boot screen cannot type; use letters, numbers and ordinary symbols.`), as is one over 254 characters (`That password is longer than 254 characters, which is all GRUB can take when it asks for it.`), and two that differ (`Those two were different. Let us try again.`). Empty asks `Without a password the disk is not encrypted and anyone holding this computer can read it. Install without one? (yes/no) `; only `yes` goes on, and anything else asks for a password again.
5. The time zone and the name. `Time zone, for example Europe/Lisbon [<this computer's, else UTC>]: ` takes a zone the computer knows (`That is not a time zone this computer knows.`), and `Name for this computer [<a name made from the computer's model>]: ` takes lowercase letters, numbers and hyphens (`A name can have lowercase letters, numbers and hyphens, and must start and end with a letter or number.`).
6. One line says what will happen: `This ERASES everything on /dev/vda (64 GB QEMU HARDDISK: empty) and puts Bombadil there, encrypted.` (`, encrypted` only with a password). The one thing typed to go on is the disk's own name: `To go on, type the disk's name (/dev/vda): `. Anything else ends with `Error: That was not the disk's name; nothing was changed.` and the disk is untouched.
7. The program prints a `==>` line for each step: `Checking the disk` (it refuses a computer that did not start in UEFI mode, the stick, a disk with a mounted part and one under 16 GB, before it changes anything), `Partitioning /dev/vda` (a 1 GiB EFI partition and the rest), `Locking the disk with your password` (with a password only: LUKS2, a key file the initramfs holds so the password is typed once, and a recovery key), `Creating the filesystem` (btrfs with `@`, `@home`, `@snapshots`, `@log` and `@pkg`), `Copying the system (a few minutes)` (the read-only system image, not what the stick's own session wrote, with the kernel in the root's own `/boot` so an undo takes the kernel back with the system), `Setting up the system`, `Preparing the home folder`, `Bringing your things along`, `Adding the drivers this computer needs` (only on a computer with a newer NVIDIA chip or a Wi-Fi chip that needs Broadcom's own driver; the line under it says which, and the driver comes from the stick, so no network is needed), `Setting up undo`, `Making it start`, `Checking the result` and `Keeping a record`, and, when programs were installed on the stick after it started, `Bringing the programs you installed on the stick` last.
Closing the window (Super+Q, Alt+F4) or pressing Esc in the pill only puts the installer away, and typing `install` shows it again; Ctrl+C gives up at any of the questions, which the first screen says. Once the disk's name is typed the install runs to its end: Ctrl+C does nothing from here on, and `restart` and `shut down` answer that Bombadil is still being installed.

8. Setting up the system makes the machine id, the user `user`, lingering for `user` (`/var/lib/systemd/linger/user`, so that coding sessions outlive a crash of the compositor), the time zone, the keyboard and the name, and enables `greetd`, `NetworkManager`, the clock, the disk trim timer and the cleanup timer. With a password it is also `user`'s password; without one `user` has none, and either way `sudo` asks for none (`packaging/bombadil/root/etc/sudoers.d/bombadil`). Setting up undo creates snapper's configs `root` and `home` (`TIMELINE_CREATE=no`, `NUMBER_CLEANUP=yes`, no hourly points; `root` gets one restore point per turn and keeps 30, `home` gets two, before and after it, and keeps 60, once the cleanup timer has run) and takes no restore point yet. Making it start writes GRUB with a hidden menu (tap Esc at the start to see it; its third line is `Bombadil (safe graphics)`, [flow 33](#33-a-black-screen-and-safe-graphics); after a start that did not reach the desktop it shows by itself, [flow 36](#36-a-start-that-does-not-work)) and, for a disk with a password, the screen it asks on: the dark ground with the mark, in Inter ([keys and timings](keys-and-timings.md#the-installer-and-the-first-screen)). The restore point named `Bombadil <version>, as installed` is taken after `Keeping a record`, as the last step before the programs from the stick are brought.
9. Bringing your things along copies `.claude`, `.claude.json`, `.codex`, `.config/bombadil`, `.local/state/bombadil/desk.toml`, `.local/state/bombadil/tips.json`, the promises and watchers (`.config/systemd/user` and `.local/state/bombadil/standing`), the apps made on the stick (`Apps`) and the browser's profile from the live home when they exist, and the Wi-Fi networks joined on the stick, so that an AI chosen and signed in on the live system carries over. So do the name and the voice (`persona.toml` is in `.config/bombadil`), the desk's places and what Tips has taught, the days of use and the tips tried, so the first week does not begin again on the disk.
10. With a password, the recovery key is shown on the screen only, after the last step: `Your recovery key. If you ever forget the password, this opens the disk. Write it down or take a photo of it now:` and the key, eight groups of eight letters. It is not written to the log, which is copied onto the new disk. The disk keeps it in `/var/log/bombadil/recovery-key` (mode 600), inside the encrypted disk and outside every restore point, until the person says they saved it: the first start of the installed system puts it on a card with a QR code ([flow 37](#37-the-recovery-key-once)). Where there is no terminal to show it on, the program says `The recovery key could not be shown here; the new system keeps it in /var/log/bombadil/recovery-key until its first start shows it.`
11. The program prints `Installed. Take out the USB stick, then Restart.` and asks `Take out the USB stick, then press Enter to restart. `; Enter restarts the computer. On a computer with too little free memory (under about 5 GB) the system still runs from the stick, and pulling it would take the restart with it: there the words are `Installed. Restart, and take out the USB stick when the screen goes dark.` and `Press Enter to restart, and take out the USB stick when the screen goes dark. `
12. At power-on a disk with a password shows GRUB's screen and asks for the password there, once; the system then opens the disk again with the key it holds. A disk with no password shows no screen and, after a start that reached the desktop, no menu ([flow 36](#36-a-start-that-does-not-work)). The desk opens without a login screen. If the live system had chosen an AI (its `~/.config/bombadil/config.toml` was copied), the installed one starts with that choice: when the copied sign-in still holds, the pill asks nothing; when it does not, agentd starts the sign-in at once, or says there is no network ([flow 2](#2-signing-in-to-a-provider-from-the-pill)). It asks `Which AI should run this computer?` only when no choice was copied ([flow 1](#1-first-boot-and-setup)), and asks the name card again only when no `persona.toml` was copied. The first boot of the installed system may say `Welcome home, Alex. Undo works from here.` (Plain and Quiet: `Installed. Undo works from here.`), once, when the greeting is on and restore points work ([flow 19](#19-the-name-card-and-the-greeting)). From the first turn there is a restore point, and [flow 7](#7-undo) works.

Until the install, the pill says what is missing in its own words: `Undo starts once Bombadil is installed. The live system keeps no restore points.`

`MODE=install scripts/test-vm.sh` runs the live checks, installs to a scratch disk in a virtual machine, boots the result and tests undo across a reboot; `MODE=installed scripts/test-vm.sh` boots the disk that run left, for its second boot. A build for the virtual-machine tests adds boot entries `02` to `06` to the stick's menu (a serial console with the smoke test, an install, an install with a password, a refresh, an install that is updated); a release has `01`, `Bombadil`, and `10`, `Bombadil (safe graphics)`. [VM testing](../contributing/vm-testing.md) has the rest.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The wrong disk is picked | Only the disk's own name typed in full goes on, and that is the last guard. A disk with data is listed with what is on it (`Windows is on it`, `2 partitions, not Bombadil`) and is erased all the same once its name is typed. The stick it started from, an install image, a disk with something mounted and one under 16 GB are listed and cannot be picked | `packaging/bombadil/root/usr/bin/bombadil-install` (`guided`, `probe`), `src/bombadil/installplan.py` (`list_disks`) |
| The window is closed, Esc is pressed or Ctrl+C is typed while it installs | The install goes on. After Esc the pill says `The installer is still open. Type install to see it again.`, and `install` shows it again after any of them | `packaging/bombadil/root/usr/bin/bombadil-install` (`held_session`, `hold_keys`), `src/bombadil/launcher.py` (`close_details`, `_install`) |
| The disk name is not typed | `Error: That was not the disk's name; nothing was changed.` and exit status 1, with the disk untouched | `packaging/bombadil/root/usr/bin/bombadil-install` (`guided`) |
| The computer did not start in UEFI mode | `Error: This computer did not start in UEFI mode, which Bombadil needs. Restart it from the USB stick's UEFI entry.` before anything on the disk changes | `packaging/bombadil/root/usr/bin/bombadil-install` (`probe`) |
| The system image holds no kernel | `Error: No kernel found under <image>/usr/lib/modules` before the disk is touched | `packaging/bombadil/root/usr/bin/bombadil-install` (`probe`, `newest_kernel`) |
| A copied kernel module is damaged | `Error: a copied kernel module is damaged (<file>). The USB stick may be damaged: write it again, or try another stick`, before GRUB is written, and then the message for a stop after the disk was erased | `packaging/bombadil/root/usr/bin/bombadil-install` (`check_modules`, `verify_system`) |
| A step fails part-way | The program stops with that step's own message and then says what state the disk is in: before the disk changed, `The install stopped before anything on the disk was changed.`; after it was erased, `The install stopped after the disk was erased, so it does not start yet. Nothing on the USB stick changed: run the install again.` The new filesystems are unmounted and an opened disk is closed | `packaging/bombadil/root/usr/bin/bombadil-install` (`cleanup`) |
| The password cannot be typed at GRUB, or two differ | The messages in step 4, and the question again; nothing is changed | `packaging/bombadil/root/usr/bin/bombadil-install` (`password_problem`, `ask_new_password`) |
| The person leaves the password empty | Asked once more whether to install without one. With `yes` the disk is not encrypted, the screen is not shown, and `user` has no password | `packaging/bombadil/root/usr/bin/bombadil-install` (`ask_new_password`) |
| A driver does not fit, is not on the stick, or has no room | A warning with the reason (`NVIDIA's open driver does not work with this version of Linux (<version>)`, `this USB stick does not carry ...`, `there is not room on the disk for ...`), then `the install goes on without it. Later, type "this computer" in the pill to see what needs a driver`. The computer starts with the drivers Linux has | `packaging/bombadil/root/usr/bin/bombadil-install` (`add_drivers`) |
| The disk's password and the lock screen's | They are the same word at the install. `set a password` later changes the account's, which the lock screen asks for, and the disk keeps its own; the line says so | `packaging/bombadil/root/usr/bin/bombadil-install` (`ask_new_password`), `src/bombadil/launcher.py` (`_password`) |
| The recovery key was not copied down | The first start of the installed system shows it on a card, and every start after until the person says `I saved it` ([flow 37](#37-the-recovery-key-once)). Until then the copy is `/var/log/bombadil/recovery-key` (mode 600) | `packaging/bombadil/root/usr/bin/bombadil-install` (`record`, `show_recovery_key`), `src/bombadil/recovery_card.py` |
| A kernel update, and then undo | The kernel and the initramfs are in `@/boot`, inside the system, so an undo puts back the kernel that goes with its modules. A restore point from before the kernel moved there has none of its own: `bombadil-rollback` refuses it with `restore point <n> has no kernel of its own and cannot start`, and nothing changes | `packaging/bombadil/root/usr/bin/bombadil-rollback` |
| The first undo | The `Bombadil <version>, as installed` restore point exists, but undo goes back to a turn's restore point only, so the first undo goes back to the start of the first turn | `src/bombadil/launcher.py` (`_undo`), [restore points](../architecture/restore-points.md) |
| More than 30 turns have run | When `snapper-cleanup.timer` next runs, snapper's number cleanup is configured to delete the older restore points, so undo cannot reach them. Until then more than 30 can exist, and no check on a machine has waited for a deletion; see the caveat in [restore points](../architecture/restore-points.md#retention-and-pruning) | [restore points](../architecture/restore-points.md#retention-and-pruning) |

## 14. The AI resting

**The person wants** their apps and files to carry on, and to be told plainly when asks will run again, when the AI account has run out of plan or spending, or when they have paused the AI themselves.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant C as the provider CLI
    participant R as rest.json
    U->>P: write a haiku about rain
    P->>A: prompt
    A->>C: the turn
    C-->>A: result, refused for the account's limit
    A->>R: set_limit, written before anything is said
    A-->>P: event rest, then turn_end requeued with the cut-off line
    A-->>P: setup resting, the ask is back at the front of the queue
    U->>P: open passwords
    P->>A: prompt, a launcher word, answered at once
    A->>R: _rest_watch compares the clock with until plus 60 s
    A-->>P: setup ready, Claude is back. Running your waiting ask.
```

Running out is a state of the machine, not an error of one ask. agentd is the only writer of the state: it holds every ask that needs a model while the state lasts, says so once with the time the provider gave, and lets everything else go on. The state is kept per provider, in `rest.json` in the state directory, so a weekly limit and a pause survive an agentd restart (`src/bombadil/rest.py`). It has three causes: `limit` (a plan window), `spend` (a spending cap or credits used up) and `hand` (paused by the person). How the stone, the chip and the field look is in [the interaction model](README.md#while-the-ai-rests); how it is built is in [the poor man switch](../architecture/poor-man-switch.md).

1. A turn is refused for the account's limit. `providers.limit()` reads the CLI's result as the account's own limit, or a CLI that waits the limit out by itself is stopped (`AgentD._refusal`, `_limit_wait`). A refusal (a 429) that carries the CLI's own code `usage_limit_reached` rests the machine by itself, whatever else its words say, except the throttle's own words (`temporarily limiting requests`, `overloaded`, `high load` and the like), which always mean a busy moment and never rest it (`Claude.LIMIT_CODES`, `Claude.BUSY`). The window and its reset come from the CLI's `rate_limit_event`, or from `api_error_params` when there was none. Without a code, a window the CLI reports as rejected, or the CLI's words for a used-up quota (`You've hit your 5-hour limit`, `weekly limit` and the like), say it; a code this version does not know is not taken on the window alone, the words must say it. A model or a context size that needs paid credits is an entitlement check, not a used-up quota, and never rests the machine (see the table). A `!` command is never refused for a limit. agentd writes `rest.json` first, so a restart finds it (`rest.set_limit`), and sends a `rest` event with the provider, the cause, the window and the time. The turn does not end in an error: it ends with `turn_end` marked `requeued` and the cut-off line `Claude hit its limit partway, after changing 2 files. It carries on at 06:24.` (`rest.cut_off`), or the resting line itself when it changed nothing. A turn that changed nothing leaves an empty restore point, which `Undo` goes past (`skip_restore_point`). There is no receipt ([flow 16](#16-a-picture-card)).
2. The ask goes back to the front of the queue under its own number, to run again in the same conversation, and the machine rests (`_rest_turn`, `_settle`). A turn that Stop ended is not put back. What the cut-off turn changed stays changed, and `Undo` and `Details` work on it as on any turn.
3. While the AI rests the line reads `Claude is at its limit until 06:24. Your apps and files still work.` The time is a clock for today, a weekday (`Thursday 09:00`) within six days and a date beyond; with no time from the provider the line reads `Claude is at its limit.` It stays for 12 s. A question with buttons on the line, such as `Which calendar shall I connect?`, is not covered by it, also when the pill comes up: the line comes after the question has gone, or, when one of its buttons was pressed, the next time the pill comes up or another line goes, so that what the press started is read first. The stone is the hollow grey outline and still, and the empty field says `Open or find anything. Asks wait for 06:24.` Both hold only while no coding session waits: a waiting session keeps the stone in its `needs` face (`PillState.face` tests `needsYou` before `resting`) and puts its own line in the empty field ahead of the resting hint ([flow 17](#17-coding-sessions)). A sentence that needs the agent waits as a chip labelled with the time (`06:24`), with `paused` when paused by hand, or with `limit` when there is no time. Launcher words, `!` commands, apps, background jobs and the browser panel never look at the state, so `open passwords` answers at once ([flow 11](#11-the-launcher-words-and-completing-with-tab)).

   ![The resting line, a waiting ask labelled with its time, and the field that says when asks run](../screens/resting/at-its-limit.png)

   *The scripted run refuses a turn with a real 429 from the stand-in for the API. The line reads `Claude is at its limit until 06:24. Your apps and files still work.` Under it a grey chip reads `06:24`, `write a haiku about rain` and `×`. The field reads `Open or find anything. Asks wait for 06:24.`*

4. For an ask the person typed in the pill, agentd also looks on this computer, with no model and no network, for what the sentence nearly names (`finder.find`). The line becomes `Kept for 07:27. Found on this computer:` (or `Nothing on this computer matches.`) with up to three chips under it: an app, a launcher word that only shows something, or a past ask whose steps open in `Details`. A press is `found_open`: agentd opens the thing as if its word was typed and lets go of the kept ask. The line and its chips go after 12 s, or when the ask is dropped or starts.

   ![An app and a past ask found for a kept sentence](../screens/resting/found-an-app-and-a-past-ask.png)

   *The line reads `Kept for 07:27. Found on this computer:` with two chips, `Passwords` marked `App` and `You asked: make a password manager (today)` marked `Its steps`. Two waiting chips are below them.*

5. By hand: `pause claude` or `pause the ai` rests the AI at once and `resume the ai` (or `use claude`) ends it; both are launcher words that agentd answers itself (`AgentD.rest_word`, `pause`). A click on the stone while no turn runs opens the AI card, one row per AI with a switch. The line reads `Claude is paused. Your apps and files still work.` with one button, `Resume Claude`. A pause outranks a limit, since pressing the switch back on should show what is left, and it is kept in `rest.json` until it is ended.

   ![Paused by hand, with one Resume button](../screens/resting/paused-by-hand.png)

   *The line reads `Claude is paused. Your apps and files still work.` Under it a button reads `Resume Claude`, and a chip reads `paused`, `write a haiku about rain` and `×`.*

6. A limit with a time has no button, because it lifts by itself. A spending limit, or a limit with no time, shows `Raise the limit`: it opens the provider's own usage page in the browser panel (nothing is bought here) and then reads `Try again`. `Try again` clears the limit and says `Trying Claude again. Running your 2 waiting asks.`
7. The limit lifts on the wall clock. `_rest_watch` compares the clock with the provider's time plus a 60 s grace every 60 s (`REST_POLL`), so a computer that was asleep through it wakes right, and it asks the provider nothing. The line says `Claude is back. Running your 2 waiting asks.` The ask that was cut off runs first, told what it had already changed (`_resume_notes`), and the first waiting ask is the check: if the account is still out, it is refused again and the machine rests again with the time of that refusal.

`bombadil ask` does not wait for the reset. It prints the resting line on standard error and exits 75 (`EX_TEMPFAIL`); the ask stays queued in agentd.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The result names a limit that `providers.limit()` does not recognise as the account's | The turn ends with the error line `This account has hit a usage or spending limit. Try again after it resets, or raise the limit.` and the machine does not rest ([flow 3](#3-asking-for-something)) | `src/bombadil/agentd.py` (`_limit_text`), `src/bombadil/providers.py` (`limit`) |
| A model or a context size needs paid credits (`model_requires_usage_credits`, `long_context_credits_required`) | An entitlement check, which is also a 429 and whose window may read `rejected`: the turn ends with the provider's own words as an error, for example `Usage credits required for 1M context · run /extra-usage to turn them on`, the ask is not put back and the machine does not rest | `src/bombadil/providers.py` (`ENTITLEMENT_CODES`, `limit`), `src/bombadil/agentd.py` (`_refusal`), `tests/test_limit.py`, `tests/test_agentd_rest.py` (`test_an_entitlement_check_that_is_a_429_with_a_rejected_window_is_an_error_not_a_rest`) |
| The provider's time is already past (a clock that is off, or a window that rolled over) | The time is not kept. The line gives a time five minutes ahead (`RETRY_AFTER_REFUSAL`, 300 s) and the first ask after it, and a minute of grace, is the next try | `src/bombadil/rest.py` (`resolve`) |
| Stop is pressed as the limit hits | Stop wins: the ask is not put back. The limit is still remembered and the machine rests | `src/bombadil/agentd.py` (`turn`, `_rest_turn`) |
| An app's ask has to wait | It replaces that app's older waiting ask, which goes with no line: at most one chip per app, so an app on a timer cannot fill the queue | `src/bombadil/agentd.py` (`_replace_app_ask`) |
| agentd restarts while the AI rests | The restarted agentd reads `rest.json` and rests at once, with the same time or pause. Its queue is in memory, so the kept asks are gone and have to be typed again | `src/bombadil/agentd.py` (`_settle`), `src/bombadil/rest.py` |
| A sign-in ends | The login may be for another account, so its limit is cleared and the first ask is the check. A pause by hand stays | `src/bombadil/agentd.py` (`_run_signin`, `_watch_external`) |
| A press on `Raise the limit` finds the page will not open | `Could not open the link: <reason>`, and the button stays `Raise the limit` | `src/bombadil/agentd.py` (`rest_action`) |
| `resume` while the AI is not paused | `Claude was not paused.` Or, when its limit is still on, the resting line | `src/bombadil/agentd.py` (`pause`) |
| The AI is not signed in or agentd is not there | The setup lines of [flow 2](#2-signing-in-to-a-provider-from-the-pill) and the offline line of [flow 3](#3-asking-for-something) come first; resting is only for a provider that can be asked | `src/bombadil/agentd.py` (`_describe`, `_settle`) |

## 15. Mail

**The person wants** to hear that mail from someone they know has come, to answer it or have the agent draft the answer, and to be the one who presses Send.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant S as bombadil-mail
    participant W as the Mail window
    S-->>A: push new_mail, from someone known
    A-->>P: notice, Priya Shah: Launch date by noon?, with Reply and Open
    U->>P: press Reply
    P->>A: notice_action, reply
    A->>S: draft, reply_to the mail, created_by person
    A->>W: show the reply box
    U->>W: press Send
    W->>A: press, with the draft id and the fingerprint
    A->>S: send, once
    S-->>A: receipt
    A-->>P: notice, the receipt, with Open in Gmail
```

The Mail window, the service that keeps the mail and Thunderbird as the unseen engine are described in [Mail](../architecture/mail.md). Mail is partly shipped: one window and the service are on `main`, tested on a fake engine and, where one is installed, on a real Thunderbird against a local mail server. No real Gmail, Outlook or iCloud account has been tried, so the notices below are what the code does, not what a real inbox has been seen to do. With no mail service agentd costs one failed connect every five seconds and says nothing.

1. agentd subscribes to the service over `mail.sock` (`mail/watch.py`, `Watch`). When mail comes, `Says.new_mail` says it only when the sender is known to the person, the mail is unread and in the inbox, and it was not said before. A stranger's mail waits in the Mail window. The notice is one line above the pill, `Priya Shah: Launch date by noon?`, with the chips `Reply` and `Open`, and it goes after 300 s. It is a notice, not the pill's own line: agentd keeps one stack of at most four, newest first, each with at most three chips, and the shell draws it (`src/bombadil/notices.py`, `shell/NoticeChips.qml`). What a sender wrote is cleaned to one line first (no control or direction-flipping characters; the name cut at 40 characters and the subject at 120).
2. A press on a chip is `notice_action`. agentd first checks that the client is the person's and not a process of an agent's turn (`_persons`). The handler runs once: a second press while it runs does nothing. `Open` shows that mail in the Mail window. `Reply` asks the service for a draft with `reply_to` the mail and `created_by` `person`, and brings the window in on the reply box. The notice ends when its handler is done.
3. The agent can draft too, with its `mail_draft` tool (`src/bombadil/mail/tools.py`). It has no tool that sends. agentd says `Reply to Priya is ready. Sending is yours.` as a notice with `Open`, which stays until the draft is sent or put away, and the Mail window slides in on it. The first time this ever happens the line adds `I never press Send for you. Change anything in it first if you like.` (kept in `told.json`, so it is said once on a computer). The reply box shows the warnings the service found, such as an address nobody typed.

   ![A reply written by Bombadil in the Mail window](../mail/screens/mail-reply.png)

   *The window on the fake engine, so every person and address in it is invented. The open mail is `Launch date by noon?` with a reply box under it, `Written by Bombadil`, a Cc address with an amber warning that starts `New address:` and says the person did not type it, and the `Send` button with an orange ring and `Yours: Send` beside it.*

4. `send it` typed alone is not a send. While a draft waits (agentd asks the service), `send`, `send it`, `send that` and `send this`, with `yes`, `yeah`, `ok`, `okay`, `please` or `go ahead and` before or `now` or `please` after, are answered by agentd with no model: the window comes in on Drafts and the line reads `Sending is yours. It's under the pointer.` A reply or a ticket on a card in the bar is answered the same way, with no window to bring in ([flow 20](#20-a-message-a-reply-and-the-press)), and so is a button the machine has left its pointer on in the browser, which comes before the other two ([flow 38](#38-the-machine-works-in-the-browser-and-the-person-takes-the-wheel)). With no draft waiting, or with a question mark, the words go to the agent like any other sentence ([flow 11](#11-the-launcher-words-and-completing-with-tab)).
5. The person presses `Send`. The button is armed 350 ms after it can be pressed (`ARM_MS`), and 1800 ms when the draft in the box was changed by somebody else just before (`ARM_CHANGED_MS`, the case after an agent's edit), so a click on its way elsewhere is not a press. The window sends `press` with the draft's id and fingerprint to agentd. `Outbox.press` refuses a sender it cannot name and a process inside an agent's turn, writes one row to `presses.jsonl` (never any mail text), and asks the service to send, once, within 90 seconds. The service checks that the fingerprint it holds is the one the window drew, writes `sending` before it asks the engine, and answers with a receipt ([Mail, a send](../architecture/mail.md#a-send)).
6. The receipt is a notice, `Sent.` or the service's own line, in the `done` tone for 120 s, with an `Open in Gmail` chip when the provider has a web page. The `is ready` notice is taken away. The agent's next turn is told `the person pressed Send: ...`.
7. The words `mail`, `email`, `inbox`, `my mail` and the like open the Mail window with no model, ahead of the person's own apps ([keys and timings](keys-and-timings.md#the-launcher-words)).
8. Mail is the one of these that has a window of its own. A message from Slack and a web page's notification come as the same kind of line, with `Reply` and `Open`, and the reply is a card in the bar, not a window ([flow 20](#20-a-message-a-reply-and-the-press)).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The mail service is not running | No notice comes, because nothing is pushed. A press on `Reply` turns its notice red with `Mail is not running yet.` for 20 s, and a press on `Send` answers `Mail is not running yet. Nothing was sent.` | `src/bombadil/mail/watch.py` (`Says.new_mail`, `DOWN`), `src/bombadil/outbox.py` (`MAIL_DOWN`) |
| Mail from a stranger, or mail already read, or not in the inbox | No notice. It waits in the Mail window | `src/bombadil/mail/watch.py` (`Says.new_mail`) |
| A press on `Send` comes from inside an agent's turn (a window the agent opened) | `That press came from inside an agent's turn, and sending is yours. If this is your own window, close it and open it again from the pill. Nothing was sent.` | `src/bombadil/outbox.py` (`Outbox._press`) |
| The service takes a send and does not say whether it went | A red notice that stays: `I can't tell whether that went. Look in Sent before you press Send again.` Nothing retries it; only the person's own second press, after looking in Sent, can | `src/bombadil/outbox.py` (`UNKNOWN_LINE`), `src/bombadil/mail/watch.py` (`Says.pressed`) |
| A draft is sent and nobody pressed Send here | The receipt says so: `That was not your press on Send.`, in the red tone, and it stays | `src/bombadil/mail/watch.py` (`Says.sent`) |
| A chip's handler fails | The notice turns red, `Could not do that: <reason>`, for 30 s | `src/bombadil/agentd.py` (`_notice_action`) |
| An app of the person's called `mail` stands in the apps directory | The real window will not open, so that its Send is never the one an app drew: the word `mail` answers `Could not open Mail: an app of yours called mail stands in front of Mail; rename it to open Mail`, and a chip that shows the window turns its notice red with `Could not do that: ...` and the same reason | `src/bombadil/launcher.py` (`MAIL_SHADOWED`, `open_mail_window`), `src/bombadil/agentd.py` (`_notice_action`) |
| Five mails come in a burst | The stack holds four. The oldest notice that is neither red nor a line to keep makes room, then the oldest line of a promise or a watcher, which comes back when there is a place, then a line before a meeting. A red one goes only when all four are red, so a send nobody is sure of is not pushed off | `src/bombadil/notices.py` (`Notices.post`) |
| `send it` with no draft, no card and no button in the browser waiting | It goes to the agent as a sentence | `src/bombadil/agentd.py` (`handle`), `src/bombadil/launcher.py` (`is_send_word`) |

## 16. A picture card

**The person wants** a picture of something about the machine, drawn from the machine and not from memory, and to open what is in it.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant M as sysmap
    participant K as the card in the bar
    U->>P: how am I connected
    P->>A: prompt, a picture phrase
    A-->>P: event local, start, Drawing how you're connected
    A->>M: capture network, no model
    M-->>A: a diagram card
    A-->>K: event card
    A-->>P: event local, done, Showing how you're connected.
    U->>K: click the NetworkManager box
    K->>A: open, unit, NetworkManager.service
    A-->>P: event local, Showing NetworkManager.service.
```

A picture is a `diagram` card: a shape (`chain`, `layers`, `compare` or `timeline`), up to twelve boxes and the links between them, made from data and laid out the same way every time. The shapes, the pictures the machine draws from itself and how they are made are in [cards and pictures](../architecture/cards-and-pictures.md). A picture comes by three doors.

1. A picture phrase typed in the pill, with no model. It must be the whole sentence, exactly (`how am I connected`, `what starts when I boot`, `where did my disk go`, `what's playing where`, `my screens`, and the like), and `what does NetworkManager need` draws one service. agentd answers with a `local` event that starts as `Drawing how you're connected`, reads the machine (`sysmap.capture`, half a second for most of them; `BOMBADIL_BUDGET_SCALE`, from 1 to 20, multiplies the time on a slow machine), sends the card as a `card` event and ends the `local` event with `Showing how you're connected.` ([flow 11](#11-the-launcher-words-and-completing-with-tab)). Like every launcher word it works while the AI rests ([flow 14](#14-the-ai-resting)).
2. The agent's tools. A longer or different sentence goes to the agent, which has `system_map` for the same pictures (a subject, a pointer and one line from the agent; the facts are the machine's) and `show_card` for a diagram it draws itself. agentd checks every card again (`cards.accept`) and answers `card_ack`, whether it was shown. For Claude a `show_card` call is drawn as it is written: the frame and the first boxes appear with `drawing…` where the source is, and the whole card swaps in place.
3. A receipt. After a turn that changed the network, the disks, the sound, the screens or a service, agentd compares the part as it was before the turn with how it is after, and when something changed it draws that, with `receipt` set, just after the closing line ([flow 3](#3-asking-for-something)).

In the bar (`shell/CardHost.qml`, `shell/PillState.qml`) there is one picture at a time and a newer one replaces it. One that comes while the person writes in a message or task card waits until the card is left with nothing unsent of theirs in it, or has gone; it does not wait for a reply that was sent or a draft only the agent wrote ([flow 20](#20-a-message-a-reply-and-the-press)). It shows a title, `from this machine` or `drawn by the agent`, a `×`, the picture (it scrolls when it is taller than the card allows) and the card's one sentence, three lines at most. A picture that was asked for keeps the line that came with it and stays until Esc, the `×` or the next turn. A receipt was not asked for: it goes with its line, after 15 s, and resting the pointer on it keeps both. A window opened on the stage (an app, a panel, the Brain) takes the picture away, unless it was drawn in the last 2.5 s or a box in it was clicked in the last 5 s. A full-screen window hides it until the window is gone.

A box that names something opens it, with `open` and a kind: `path` (a folder or a text file in the drawer, any other file with its app), `unit` and `package` (their status in the drawer), `url` (the browser panel, [flow 9](#9-the-browser-panel-and-a-link-from-the-terminal)) and `turn` (that turn's steps, as in [flow 10](#10-opening-the-details-drawer)). agentd checks the target again before it acts on it (`cards.check_opens`).

The bar draws three more kinds of card, `message`, `task` and `list`, from the person's connections and from a program's notification ([flow 20](#20-a-message-a-reply-and-the-press)). agentd makes them. The agent cannot: `show_card` takes pictures only.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The machine cannot be read (no PipeWire, Hyprland not answering) | A red line with the reason in one sentence, such as `Could not read the sound: PipeWire did not answer.` An earlier picture is put away, so the error is not read as being about it | `src/bombadil/sysmap.py` (`Unavailable`), `src/bombadil/agentd.py` (`picture`), `shell/PillState.qml` |
| The agent, or any process of an agent's turn, sends a `message`, `task` or `list` card | Nothing is drawn. `show_card` refuses the kind with `Messages, tasks and lists come from your connections, not from show_card.`, and a card that arrives on agentd's socket from a client is checked as a picture only and answered with the same sentence in `card_ack` with `shown` false | `src/bombadil/cardtools.py` (`show_card`), `src/bombadil/cards.py` (`accept`), `src/bombadil/agentd.py` (`_card_message`) |
| The agent's card is not valid | Nothing is drawn. The agent is told what to fix (`card_ack` with `shown` false and the errors) and tries again | `src/bombadil/cards.py` (`accept`), `src/bombadil/agentd.py` (`_card_message`) |
| No bar is connected | Nothing is drawn, and the agent is told so (`card_ack` with `shown` false) | `src/bombadil/agentd.py` (`_card_message`) |
| agentd is lost while a picture is half drawn | The half-drawn picture is put away, since it will not be finished. A whole picture stays | `shell/PillState.qml` (the lost handler) |
| A `show_card` call fails or never finishes | The half-drawn picture is taken back (`gone`) | `src/bombadil/agentd.py` (`_clear_streams`) |
| A box names a file that is gone, a turn that is not kept, a page that will not open or a kind with nothing to open it | `<name> is not there.`, `The details of turn N are not kept.`, `Could not open the page: <reason>.` or `Nothing here opens <name>.` | `src/bombadil/launcher.py` (`open_thing`), `src/bombadil/agentd.py` (`open_thing`) |
| A box is clicked while agentd is not there | Nothing is sent. The line flashes `Not connected to the agent yet.` for a moment | `shell/PillState.qml` (`openThing`) |
| A turn changed nothing, was a `!` command, or the agent drew its own picture | No receipt | `src/bombadil/agentd.py` (`_receipt`, `turn`) |
| `explain` is `brief` in the config file | No receipts. Picture words and the agent's pictures still work | `src/bombadil/agentd.py` (`turn`), `src/bombadil/config.py` |
| Other tasks ran beside the turn | No receipt: its before and after would show their changes as its own | `src/bombadil/agentd.py` (`turn`) |
| Another turn starts before the receipt is ready | No receipt: it is drawn only if no turn runs and the closed turn is the one it is for | `src/bombadil/agentd.py` (`_receipt`) |

## 17. Coding sessions

**The person wants** to run Claude Code, Codex or a shell on a project, to close its window and find the work still going, to bring it back by typing its name, and to be told when one of them needs an answer.

Coding sessions are on `main` ([coding sessions](../architecture/coding-sessions.md) says how they are built, [Building on Bombadil](../design/dev-brief.md#the-rules) is the brief). This flow follows what is built: sessions that outlive their window and come back by name, the dots that say whose turn it is, and the plain own copy of a repository. What the brief only designs is not described as present: a fence that takes `sudo` away from a session, undo for a session, handing the person's words into a session, and trying, reading and shipping a change. A session runs as the person with the person's rights, it is not a turn, and no restore point is taken for it ([flow 7](#7-undo)).

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant Z as zellij in its own scope
    participant T as claude, codex or shell
    participant V as foot viewer
    U->>P: claude spike
    P->>A: prompt, a launcher word, answered at once
    A->>Z: zellij attach --create-background, in a systemd scope
    Z->>T: bombadil dev run, the tool as it is
    A->>V: footclient attaches to the session
    T-->>A: hooks through bombadil-signal
    A-->>P: dev message, the dots and the line
    U->>V: close the window
    Note over Z,T: the session runs on
    U->>P: claude spike
    A->>V: a viewer again, mid-sentence
```

1. The person types `claude spike`, `codex spike` or `shell spike` (`launcher.DEV_RE`). `spike` is a folder of `~/Projects` (`paths.projects_dir()`, which `BOMBADIL_PROJECTS` moves). The name is folded as the launcher folds every word, so capitals, spaces, hyphens and underscores do not count: `claude myapp` also names a folder called `My App`. A second word names the session's role, as in `claude spike reviewer`. A session is called `<role> on <Project>`, and the role is the tool's name when none is given, so `claude spike` makes `claude on Spike`. A role is a short word of letters, digits and dashes, 24 characters at most (`dev.ROLE_RE`). A word that names no folder is no session word: `claude what is this` goes to the agent as a sentence. The line reads `Starting claude on Spike`, then `Started claude on Spike.` for 5 s (`Launcher.doing`, `Dev._start`).
2. The first Claude or Codex session on a repository works in the checkout itself. While a live Claude or Codex session holds the checkout (one of Bombadil's, or one started by hand in exactly that folder), a further one gets its own copy: a git worktree at `~/Projects/.work/<repo>/<role>` on the branch `bombadil/<role>`, and the line reads `Started reviewer on Spike in its own copy.` A folder that is not a git repository gets none, and the line reads `Started reviewer on Spike in the same folder, which is not a git repository.` A session that had a copy keeps it when it starts again. A shell always opens in the checkout and never takes it from anyone.
3. agentd starts the tool unchanged in a zellij session nobody sees. The command line is the tool's own, named and pointed at its conversation (`dev.command_for`): `claude --session-id <uuid> -n "<role> on <Project>"`, `codex --no-daemon`, or `$SHELL`; Claude and Codex go through `mise exec --` when `mise` is installed. The zellij session is `bombadil-<project>-<role>`, run with `share/zellij/config.kdl`: locked, with no keys of its own (every key reaches the tool), no frames and no tips. zellij still opens its tab and status bars, which `Dev._bare` closes within 3 s. The whole sits in its own systemd scope, `bombadil-dev-<project>-<role>-<run>`, in a slice for the project, outside agentd, the bar and the compositor; where systemd cannot make a scope (`procs.scope_supported()`) it has none. In the pane, `bombadil dev run <key>` runs the tool and, when the tool ends, reports how it ended and ends the zellij session.
4. The window is only a viewer: `foot` attached to the zellij session, through `footclient` when `foot --server` runs (the `hyprland.start` hook starts it), with the app id `bombadil-session-<project>-<role>` and the title `<role> on <Project>`. The `bombadil-sessions` rule in `share/hypr/bombadil.lua` makes it floating, centred, 86% of the monitor wide and 80% high. Closing it only detaches: the session runs on, and agentd, the bar or the compositor restarting touches none of them. zellij keeps 50 000 lines of scrollback.
5. The tool's hooks say what the session is doing. The managed settings the image ships (`/etc/claude-code/managed-settings.d/50-bombadil.json`, `/etc/codex/requirements.toml` and `/etc/codex/config.toml`) run `bin/bombadil-signal` on the tool's events. It trims the event, hands it to agentd's socket and returns at once; it skips the machine's own agent (`BOMBADIL_OS=1`, never a session of [remote control](../architecture/coding-sessions.md#sessions-served-by-remote-control)), and when agentd is not there it leaves the line in `signals.jsonl` for agentd to read when it starts. `Dev.signal` turns the events into a state for each session, `working`, `idle`, `asked`, `done` or `failed`: a prompt or a tool result makes it `working`, a question or a permission prompt `asked`, the end of a turn `done` (`idle` while its window is in front), a failed turn `failed`. Two more states do not come from a tool's hooks: `asleep`, set when agentd reads a registry that holds a session that was running before a restart, and `ended`, set when the person ends a session or its tool exits cleanly. agentd alone writes the registry, `sessions.json` in `dev/` of the state directory (`paths.dev_dir()`), and sends every bar a `dev` message when something the bar shows changed (a burst of events goes out as one).
6. Typing the name again brings the session back. These are launcher words ([flow 11](#11-the-launcher-words-and-completing-with-tab)): answered at once, never queued, also while a turn runs, and a typed one is a line in `history` like any other. Mail's words, the brain's, the model words, the panel words, those of Tips, Autopilot, messages, connections and the day, `calendar` and `noticed` are never shadowed by a project (`launcher._fixed_word`): `open mail` opens Mail whatever `~/Projects` holds, and `claude mail` names the project.

   | Typed | The line |
   |---|---|
   | `claude spike` while it runs | `Back to claude on Spike.` Its window comes to the front, or a viewer opens when none is, mid-sentence with its scrollback |
   | `claude spike` while it is asleep or failed | `Resumed claude on Spike.` It resumes by its conversation (`claude --resume <id>`, `codex --no-daemon resume <id>`). A shell, a Codex session whose id never arrived and a session that was ended start again from nothing: `Started claude on Spike.`, in its copy when it had one |
   | `spike` or `open spike` | The project's most recent session (Bombadil's own before one that only its hooks show, then the running ones first), or `Nothing runs on Spike yet. Say “claude spike”, “codex spike” or “shell spike”.` |
   | `reviewer`, `reviewer spike` or `reviewer on spike` | Brings that session back. A role named alone is for a role the person gave: the tool's own name never names a session |
   | `reviewer` when two projects have one | `Reviewer is on Spike and Other: say which, as in “reviewer spike”.` |
   | `codex spike reviewer` while `reviewer on Spike` is a Claude session that runs | `reviewer on Spike is a Claude session. Say “claude spike reviewer” to bring it back.` When that session is asleep, failed or ended, nothing warns: a Codex session starts under the same name and replaces the old one and its conversation (in the old copy, when it had one) |
   | `end reviewer` | `Ended reviewer on Spike. Its copy is kept.` while it ran in a copy of its own; `Ended claude on Spike.` when it had none or was not running. The zellij session is killed and its scope stopped. `end reviewer spike`, `end claude spike` and `end spike` (when the project has one session) work too |
   | `end spike` with several | `Spike runs claude and reviewer: say which, as in “end claude spike”.` |
   | `end claude spike` with none, `end spike` with none | `Claude on Spike is not running.`, `Nothing runs on Spike.` |
   | `sessions`, `coding sessions`, `list sessions` | `Opened the list of coding sessions.`, with the list in the details drawer ([flow 10](#10-opening-the-details-drawer)) |

7. Above the pill's left end, one chip for each project holds one 10 px dot for each of its sessions (`shell/SessionChips.qml`, `shell/DevState.qml`). A dot moves (it pulses) while the session works. It is lit, with a halo, when it is the person's turn: the session asked, or finished and has not been looked at. It is red when the session failed, dim when it sleeps (it is not running), and plain when it is ready. A session started by hand in a plain terminal and seen through the same hooks is a ring: `yours`, seen and never managed. More than three projects fold into one chip, `4 projects · 1 waiting`, which a click opens. The row has its place in the bar's zone, so no window covers it.
8. Resting on a chip or a dot is a peek, a small card over the chip (`shell/SessionPeek.qml`) that stays while the pointer is on the chip or on the card, goes 300 ms after it left both, does nothing on a click (also over a button it covers) and moves nothing: the session's title, then `Claude · working · own copy` (the tool, what it is doing, `own copy` or `yours`), then up to its last three lines, and what it last asked or ended with when that is not among them. The lines come from the hooks and start with `›` for a prompt, `?` for a question, `✓` for what it finished with and `✗` for a failure; agentd writes them and no model does. A click on a dot brings the session to the front. A click on a red dot that stopped opens its last screen first (`Opened the last screen of <title>.`, `bombadil dev why <key>`, any key closes it), and typing its name resumes it.
9. When it is the person's turn, a session that waits is one that asked a question or a permission, or finished or failed without having been looked at, and is not the one in front (`Dev.attention`). With nothing typed, the pill's empty field says so in the accent colour, ending in `   ⇥`: `reviewer on Spike: Run the migration on the local database?   ⇥` for one that asked, `reviewer on Spike finished: <line>` and `reviewer on Spike stopped: <line>` for one that finished or failed, `api and reviewer are waiting` for two or more, each named by its role (by its title when it has no role of its own or two names would be alike), and `5 sessions are waiting` from five. The stone shows its `needs` face for one session or more: it knocks for 9.6 s, holds still amber and glowing, and gives one beat every five minutes while the need stands (`cueMs` and `remindMs`, [the stone](keys-and-timings.md#the-stone)), also while the AI rests ([flow 14](#14-the-ai-resting)) and under a full-screen window. While a notice is on the line `Tab` goes to that one's buttons and the `⇥` is left out; else Tab in the empty pill takes the sessions in order, questions first, then those that finished, then those that failed, the oldest first in each: `Back to reviewer on Spike.`, `Nothing needs you.`, or for one that stopped and is gone `<title> stopped: <line>. Type its name to resume it.` (`bombadil dev next` in a terminal asks for the same.) From two sessions that wait, the `Needs you` card shows on the right rail ([flow 12](#12-the-desk-being-asked-for)): a row for each, `<role> on <Project>` with its question or last line cut at 70 characters and an `Open` button, the line `Tab walks these · one alone is just the line` under the title, and the strip `N need you`. A session counts as looked at when its window comes to the front (agentd follows Hyprland's `activewindow` events, and asks once when it starts), or when the person brings it by name, by Tab or by a click; the pill taking the keyboard is no window. Looking at it takes it off the line and the card; its dot stays lit while its question stands and red while it is failed.

Timings: agentd checks the sessions every 3 s (`AgentD._dev_watch`). A session that zellij does not list and whose state last changed more than 20 s ago is marked failed, `Stopped unexpectedly` (`dev.PENDING_SECONDS`). After a reboot a session of Bombadil's that was running comes back dim with `Stopped by a restart` and resumes on its name. An ended session is not shown; agentd drops its entry from the registry when it starts and finds it ended more than 30 days before (`dev.ENDED_KEPT`). A session started by hand goes with its process or its `SessionEnd` hook.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| A role that is not a short word (`claude spike a_b`) | A red line: `A session's name is a short word: letters, digits and dashes.` | `src/bombadil/dev.py` (`Dev.open`, `ROLE_RE`) |
| zellij is installed but fails, or the session does not show in zellij's list within 5 s | A red line: `Could not start claude on Spike: <the first line zellij or the system said>`, or `zellij did not start` when nothing was said. The dot is red and the session is not running | `src/bombadil/dev.py` (`Dev._launch_now`, `_wait_listed`) |
| zellij is not installed (the image ships it, a development machine may not) | A red line: `Could not open claude on Spike: [Errno 2] No such file or directory: 'zellij'`, and no red dot. Known gap: `Dev._launch_now` runs `zellij delete-session` outside any `try`, so the error goes up to `Launcher.run` and the session is never marked failed. It stays registered as running, `ready` in `bombadil dev list`, with `Starting` as its last line, and `Dev.check` does not mark it failed while zellij cannot be asked. `end claude spike` gives `Could not end claude on Spike: [Errno 2] …` after the session was already marked ended | `src/bombadil/dev.py` (`Dev._launch_now`, `Dev.end`, `Dev.check`, `Dev.listed`), `src/bombadil/launcher.py` (`run`, `failed`) |
| Starting or ending a session raises an error (a copy that `git worktree` cannot make, say) | A red line: `Could not open claude on Spike: <reason>` or `Could not end claude on Spike: <reason>` | `src/bombadil/launcher.py` (`failed`, `run`) |
| The window will not open | The session runs all the same, and the line ends with ` Its window did not open: <reason>` | `src/bombadil/dev.py` (`Dev._show`) |
| The tool will not start (not installed) or ends with an error | The window closes with its session. The dot turns red and its line reads `Claude stopped unexpectedly (exit <code>)`, and the last screen, with the tool's own words, is kept: a click on the dot shows it. A tool that is not on the path gives exit 127 and `bombadil: could not start claude: …` when `mise` is not in front of it | `src/bombadil/dev.py` (`run`, `Dev._exited`) |
| The tool ends by itself with exit 0, or a shell exits | The session ends and its dot goes. Nothing is said in the pill. agentd writes a `dev` row (`<title> ended.`) to `turns.jsonl`, and `bombadil history` shows it as a dim line | `src/bombadil/dev.py` (`Dev._exited`), `src/bombadil/agentd.py` (`_dev_signals`), `src/bombadil/watch.py` (`history_lines`) |
| zellij loses the session without a word | After the 20 s above, a red dot with `Stopped unexpectedly`. A click does nothing, because no last screen was kept; typing its name resumes it | `src/bombadil/dev.py` (`Dev.check`), `src/bombadil/agentd.py` (`dev_action`) |
| A ring (a session started by hand) is clicked | `<title> runs in a terminal of yours; Bombadil cannot bring it back.` A ring under `Remote control` answers `Remote session is steered from claude.ai/code or the Claude app, so it has no window here.` instead. No word names either. Its dot goes when its process ends or its `SessionEnd` hook runs | `src/bombadil/dev.py` (`Dev.bring`, `Dev.check`, `Dev.signal`) |
| A project named like one of the person's apps, a utility word or a desk widget | The project wins: a folder `passwords` takes `passwords` and `open passwords` from the app, and a folder `wifi` or `machine` takes those words too. The core commands (`undo`, `stop`), the sign-in, provider, picture and pause words, the model, brain, Mail, Tips, Autopilot and panel words, and the words of messages, connections and the day (`slack`, `today`, `calendar`), always win over a project | `src/bombadil/launcher.py` (`match`, `_fixed_word`) |
| agentd is down while a hook fires | The event waits in `signals.jsonl` and is played when agentd starts | `bin/bombadil-signal`, `src/bombadil/dev.py` (`take_spool`) |
| The bar loses agentd | The dots stay, because the sessions live on in their own scopes. The line in the empty field goes, and so do the `Needs you` card and the stone's knock, until agentd is back | `shell/DevState.qml` (`lost`), `shell/DeskState.qml` (`lost`) |
| agentd or the bar restarts, or the compositor crashes | No session is touched. A restarted agentd reads the registry and asks Hyprland what is in front | `src/bombadil/dev.py` (`Dev.look_at_front`), `iso/airootfs/etc/systemd/system/bombadil-live.service` |
| The computer restarts | Every session of Bombadil's that was running comes back dim, `Stopped by a restart`, and nothing resumes by itself. One that had already failed or ended keeps that state and its own line, and a session started by hand is dropped, because its process is gone | `src/bombadil/dev.py` (`Dev._load`) |

Tests: `tests/test_dev.py` (names, the registry, the states, the launch and its failures, on a fake zellij), `tests/test_sessions_qml.py` (the dots, the peek, the line and the rows, offscreen), the `# 10. Coding sessions` section of the headless desktop test (`tests/desktop/driver.py`: the real Claude Code in zellij against the scripted API, the viewer window, closing it, coming back mid-sentence, a second session in its own copy, a question that lights its dot and becomes the pill's line, Tab, an agentd restart, `end reviewer`) and the `dev-*` checks of the VM smoke run (`packaging/bombadil/root/usr/bin/bombadil-smoke`: a shell session in its scope and slice, lingering, close, back by name, end).

## 18. Away

**The person wants** to know what happened while they were gone, in a card they can glance at and put away, without a model reading anything.

The card comes when the person asks for it, and by itself in one case: a [routine](#28-tell-me-when-it-is-done) ran while they were gone (`AgentD._away_back`). They count as gone once no key and no pointer moved on any screen for five minutes. After any other break what Bombadil says by itself is one line on the pill, not this card ([flow 19](#19-the-name-card-and-the-greeting)). The card is a widget of [the desk](../architecture/desk.md), and [The desk](../design/widgets-brief.md#the-rules) is its brief.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant W as away.py
    participant K as the desk in the bar
    U->>P: show away
    P->>A: prompt, a launcher word
    A-->>P: event local, Here is what happened while you were away.
    A->>W: ask, with the sessions and the time of the ask before
    W->>W: read the tail of turns.jsonl, pick and order the rows
    W-->>A: the away message
    A-->>K: away, the card on the right rail
    U->>K: tap the title or a row
    K->>A: away, op seen
    A->>W: seen, keep the time in away.json
    A-->>K: away with no rows, the card goes
```

1. The person types `show away`, `open away`, `bring up away` or `show while you were away` (the widget words of `Away`, [flow 12](#12-the-desk-being-asked-for)). With a question mark, or in any other sentence (`what happened while I was away`), the words go to the agent. The line reads `Here is what happened while you were away.`, with ` It is back on the desk.` added when `Away` had been put away (`hide away` answers `Put Away away.`). No model is asked: `Desk.apply` answers the word, and `AgentD._desk_asked` hands `away` to `_away_asked`, which builds the card with `Away.ask`. Like any launcher word, the typed words and that one sentence are told to the agent's next turn, and nothing else.
2. The card is titled `While you were away` and sits on the right rail. By default the right rail's order, nearest the pill first, is `Needs you`, `Away`, `Machine`, so `Away` sits above `Needs you` and below `Machine` when they are all up. Its second line reads `since 09:05 · a click puts this away`, with the weekday before the time (`since Fri 17:40`) when that was not today. `since` is the time of the person's ask before this one, which is when they were last known to be at the pill; with no earlier ask in this run of agentd it is when the card was last seen (`seen_at` in `away.json` in the state directory), and with that unknown it is 24 hours back (`away.LOOKBACK`). It never reaches back more than 7 days (`away.MAX_LOOKBACK`).
3. The rows are at most four, then one more row, `and N more`. A row is a dot, a title and a second line, each cut at 44 characters; a row with no second line says `at 09:05` (with the weekday when it was not today). The order is failed (red), waiting (blue), finished (green), changed (orange), and the newest first within each. They come from four places:

   | Source | Row |
   |---|---|
   | A turn that ended in `turns.jsonl` | A failure (the CLI said no, or went away with no result): the prompt, and under it the first line of its result or `It did not finish.`. A turn that went well and changed something (it took a restore point or wrote files, and has a summary): the summary. A turn that went well and changed nothing: the prompt. A `!` command, an ask an app made, a turn the person stopped and a turn waiting for a limit to lift are not news |
   | A routine's run in `turns.jsonl` | The routine's title, and under it its last words, or `It did not finish.` One that changed the system has an `Undo` button, which takes that run back and nothing else |
   | A background job that ended | Its name (`A job` with none) and the first line of its result, red when it failed and green when it did not. A failed one has a `Why?` button while its output is kept (24 hours, `jobs.KEEP`). A job the person stopped is not news |
   | A routine that ran ([flow 28](#28-tell-me-when-it-is-done)) | Its title, and under it the first line of how it said it went, or `It did not finish.`. It has an `Undo` button when it changed the system and is still the last change |
   | A coding session ([flow 17](#17-coding-sessions)) | One that asked: `<role> on <Project>` and its question, in blue. One that finished or failed without having been looked at, in green or red. Each has an `Open` button that brings the session to the front |

4. The card goes when the person taps its title, the line under it or any row (the shell sends `away` with `op` `seen`; a button does what it says first, and then it counts as seen), or types their next ask (an ask that a coding session or a process of an agent's turn makes is not theirs and leaves the card up). agentd then keeps the time (`seen_at`), and asked again the card says what happened since the person's ask before that: what was seen is not news. A bar that connects while the card is up is sent it again.
5. When nothing happened the card is one plain row, `Nothing happened`, with the same second line. Folded, or when a window covers it, the card is a strip: `back · 3 things`, `back · 1 thing` or `back · nothing new`.

The card holds only what agentd's own files and the coding sessions' views say. It is not kept across an agentd restart (only `seen_at` is), and the bar drops it when it loses agentd.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| More than four things happened | Four rows and `and N more`. The strip counts all of them | `src/bombadil/away.py` (`ROWS`, `Away._build`), `shell/DeskState.qml` (`_applyAway`) |
| The ask was only moments after another one | The card is `Nothing happened`, because `since` is the ask before this one. The first ask of a run of agentd reaches back to the last time the card was seen | `src/bombadil/agentd.py` (`_typed`, `_away_show`), `src/bombadil/away.py` (`Away.ask`) |
| A failed job's output is older than 24 hours | The row has no `Why?` button | `src/bombadil/away.py` (`_job_item`), `src/bombadil/jobs.py` (`KEEP`) |
| `Undo` on a routine's row when something else ran after it | Nothing is undone, and the line reads `Something else ran after it. “undo” takes back the last thing first.` When that run is undone already, `That is undone already, once you restart.` | `src/bombadil/agentd.py` (`_away_undo`) |
| `Open` on a session that is gone | The card goes and the line reads `That session is gone.` | `src/bombadil/agentd.py` (`dev_action`) |
| `away.json` cannot be written | Nothing is said. The time of the last look stays in memory for this run of agentd; after a restart the first card reaches back a day instead of to the last time it was seen | `src/bombadil/away.py` (`Away._save`) |
| `turns.jsonl` is large | Only the last 400 000 bytes are read, a week of a busy log | `src/bombadil/away.py` (`TAIL`, `read_tail`) |
| agentd restarts | The card goes with it: agentd holds the card in memory and keeps only `seen_at`. The next `show away` builds it again | `src/bombadil/away.py` (`Away`) |
| The bar loses agentd | The bar drops the card. A bar that connects again is sent it when agentd still holds it | `shell/DeskState.qml` (`lost`), `src/bombadil/agentd.py` (`_greet`) |
| The person puts `Away` away (`hide away`) and asks again | `show away` brings it back and says so: `Here is what happened while you were away. It is back on the desk.` | `src/bombadil/desk.py` (`Desk._apply`) |

Tests: `tests/test_away.py` (which rows, in what order, the times and the cuts), `tests/test_agentd_away.py` (the message, the asking, the seen and the next ask), `tests/test_desk_qml.py` (the card, its strip and its buttons, offscreen) and the `# 13. Away` section of the headless desktop test (`tests/desktop/driver.py`: the rows written into the turn log, the card up on the right rail with a red and a green dot, a tap puts it away, asked again it says nothing happened, the next ask puts it away).

## 19. The name card and the greeting

**The person wants** to be called by their name, to choose how much Bombadil says, and to be greeted only when there is something true to say.

On `main` the card, the first hello, the greeting at login, the welcome back after a break, the goodbye at shutdown and the word `voice` are all there. The chip that sets the time zone, the other empty places and the Away card coming up by itself on a return in which no routine ran are Designed ([Bombadil's voice](../design/voice-brief.md#the-rules)). How it is built is in [how the voice is built](../architecture/voice.md).

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill and its card
    participant A as agentd
    participant F as persona.toml
    A->>A: sign-in turns ready, and there is no persona.toml
    A->>F: write the defaults, merry and no name
    A-->>P: persona_ask, with the three voices
    U->>P: a name, Up or Down, Enter
    P->>A: persona, the name and the voice
    A->>F: save
    A-->>P: persona, fold the card
    A-->>P: welcome, the first hello
    P->>A: welcomed
```

1. The first time sign-in turns ready and `~/.config/bombadil/persona.toml` does not exist, agentd asks the name card in place of its own `ready` line (`Voice.due`: a provider is chosen and signed in, and its tool is installed). It writes the file with the defaults first (no name, the `merry` voice, greetings on), so that any way out of the card leaves a valid file and the card is not asked again. It also writes down the day setup began (`said.json`), and counts this login as greeted, because the first hello below takes the place of the boot line. The card goes to every bar that has said hello, and to a bar that connects while the question is open. It shows on the screen that had the focus, with the keyboard already in the name field (`summonKeep` in `shell/shell.qml`).
2. The card sits above the pill, 620 px wide at most. It holds the question (`Signed in to Claude. What should I call you?` after a sign-in made in the pill, `What should I call you?` in the other cases, and `What should I call you, and how should I sound?` after the word `voice`), a name box with the placeholder `Your name`, and one row for each voice. A row shows the voice's name, the welcome it would say with the name typed so far, and, in italics, the closing sentence of a sample answer to `which app uses the most memory?`:

   | Voice | Its welcome, with no name typed | The sample answer's closing sentence |
   |---|---|---|
   | Merry | `Welcome. Let's go for a walk!` | `Chromium uses the most memory, 2.1 GB across 14 tabs. That's a lot of reading.` |
   | Plain | `Welcome.` | `Chromium uses the most memory: 2.1 GB across 14 tabs.` |
   | Quiet | `Nothing on an ordinary morning, only news.` | `Chromium uses the most: 2.1 GB.` |

   With `Alex` typed, Merry's row reads `Welcome, Alex. Let's go for a walk!`. The highlight starts on Merry, or on the saved voice after the word `voice`. The hint under the rows reads `Enter keeps Merry · Up and Down to change · Esc skips`.
3. The person types a name (one to three words, 24 characters at most: letters, marks, spaces, hyphens, apostrophes and dots, a letter first), moves the highlight with `Up`, `Down` or `Tab`, or clicks a row, and presses `Enter` to keep both. `Esc` skips and keeps the defaults. [The keys](keys-and-timings.md#on-the-name-card) lists each one. A prompt sent from the pill while the card is up skips it and goes on as an ordinary ask.
4. agentd checks the name once more, writes `persona.toml` (`name`, `voice` and `greet`) in one step, folds the card on every bar and, if the name or the voice changed, adds one line to what it tells the agent's next turn (`The user now goes by Alex and wants the plain voice.`). From then on every turn's system prompt carries one sentence about the voice, and says where the file is and what the agent may change in it. Merry asks for brisk replies, at most one in four ending in a short aside from the turn's own facts; Plain asks for one or two sentences with no aside and no sign-off; Quiet asks for one sentence, no aside and no question at the end. The words the machine writes itself (`On it`, the steps, `Undo`, the errors) are the same in every voice.
5. The first hello follows, in the voice just chosen, on the bar that answered, after `Esc` as well as after `Enter`. For a person named Alex it reads `Welcome, Alex. Let's go for a walk!` in Merry and `Welcome, Alex.` in Plain and Quiet; with no name it reads `Welcome. Let's go for a walk!` or `Welcome.` Merry's invitation changes with the days since setup: the walk on day 0 and every fourth day after it, and on the days between, in turn, `Where to today?`, `Shall we wander somewhere?`, `What shall we make?`, `Ready when you are.`, `What's on the road today?`, `Somewhere new today?` and `Let's see where this goes.` The hello is the pill's line in a mode of its own, `welcome` (`shell/PillState.qml`). It waits for the first key press or pointer move after it appeared, so that it is read and not missed, and then fades 15 s after that for the first hello and 8 s after for any other greeting. A pointer on the line holds it, it is never on screen longer than 30 s, and typing, `Enter` or `Esc` in the pill puts it away at once. On several monitors it shows on one, the screen that had the focus.
6. A greeting yields to everything else on the line: a line already up, a running turn, an error notice, the card and a full-screen window each make the bar drop it, and nothing is queued. The bar tells agentd (`welcomed`) only about a greeting it showed, and agentd records one as said (the ledger `said.json`, a mark in the runtime directory and a boot row in `turns.jsonl`) only then, so a line the bar dropped is not counted as said. A boot line that was dropped is tried again when the person is next back; the first hello is not, because this login already counts as greeted.
7. At every login, one second after the bar says hello (`BOMBADIL_GREET_DELAY` sets another), agentd may say one line, once. A mark in the runtime directory records it, so restarting agentd does not say it again. It says it only when agentd started within 15 minutes, nothing runs, sign-in is done, the card is not up and `persona.toml` exists. After a `restart` the person asked for it says nothing: that boot counts as the boot. For a person named Alex who has been here before the line reads:

   | When | Merry | Plain | Quiet |
   |---|---|---|---|
   | The first boot of a day from 05:00, a time zone set | `Good morning, Alex. Let's go for a walk!` | `Good morning, Alex.` | nothing |
   | A later boot the same day | `Welcome, Alex. Let's go for a walk!` | `Welcome, Alex.` | nothing |
   | From 00:00 to 04:59, a time zone set | `Late one, Alex.` | `Welcome, Alex.` | nothing |
   | No time zone set (the live image, a fresh install) | `Welcome, Alex. Let's go for a walk!` | `Welcome, Alex.` | nothing |
   | Three days or more since the last boot | `Welcome back, Alex. Let's go for a walk!` | `Welcome back, Alex.` | `Welcome back, Alex.` |
   | The first boot of an installed system, once, when restore points work | `Welcome home, Alex. Undo works from here.` | `Installed. Undo works from here.` | `Installed. Undo works from here.` |

   `Good morning` is said before 12:00, `Good afternoon` from 12:00 and `Good evening` from 18:00. A fact the machine can back takes the invitation's place: a coding session cut off by a restart (`batch was stopped by the restart.`), what the person made since the last boot when they were away three days or more (`Since last time you built <the apps>.`) the updates waiting, the day's first meeting still ahead (`Design review at 10:00.`), what is due within 48 hours and the agent's drafts that wait for a press ([flow 26](#26-the-day-and-joining-a-call)). The calendar's copy is given 0.6 s to answer and the line is said without it when it does not. At most two facts go in, and the whole line is at most 100 characters: when it is longer the second fact goes, then the name, then the opener, and a line that is still too long is cut. A fact is not said again until it changes, and a standing one is said again after seven days. Quiet says a fact with no hello in front of it, except after three days away.
8. The bar's idle monitor tells agentd after 300 s without input that the person is away (`BOMBADIL_IDLE_SECONDS` sets another time) and tells it again at the next input; a video being watched counts as present. agentd adds the 300 s to the time between the two messages. After a break of 30 minutes it may say one line, only when something true happened while the person was gone, and at most one in half an hour:
   - `While you were away: installed ffmpeg.` for a break of 30 minutes to 4 hours, the same in every voice.
   - `Welcome back, Alex. While you were away: installed ffmpeg.` for a break of 4 hours or more, or of 2 hours or more across midnight. Quiet leaves `Welcome back, Alex.` out until a break of three days.

   What finished comes from the turns in `turns.jsonl` (a turn's own summary, or a count when there are many) and from coding sessions that finished or failed meanwhile; a session that waits is left out, because the pill already says who waits. After three days the updates join the facts. With nothing to say there is no line. A person who was away when the bar started gets the boot line when they are back.
9. `shutdown` typed in full says goodbye in the saved voice, in the line that starts the shutdown and in the line that ends it, and waits up to a second for the line to reach the bar before the power goes. For Alex Merry says `See you, Alex.` and, from 20:00 to 04:59 with a time zone set, `Good night, Alex.`; Plain and Quiet say `Shutting down.` A coding session that is working and will stop is named: `See you, Alex. batch stops and waits for you.` in Merry, `Shutting down. batch stops.` in Plain, and for two sessions `See you, Alex. a stops and b stops. They wait for you.` Quiet says only `Shutting down.` Without a `persona.toml` the launcher's own `Shutting down` stays.
10. The person can change any of it later. The word `voice` reopens the card with the saved name and voice filled in. `Enter` saves, `Esc` leaves things as they were, and no first hello follows. Asking the agent works too (`call me Sam`, `be quieter`, `stop the greetings`): it edits `persona.toml` with its own tools, and the pill reads `Changing how I talk to you` while it does, with no `Undo` and no row in the details, because that is not a change to the system. With `greet = false` the hello, the boot line and the welcome back stop, except a line about something that failed or was put back, and the goodbye uses Plain's words. The next turn reads the file again.

The same table of words, `share/voice/lines.toml`, holds the lines of the empty places. Only the history reads it on `main` ([flow 10](#10-opening-the-details-drawer)); the other empty places keep their own text. Tips, the one-line lessons of a person's first week, have their own card and app ([flow 24](#24-the-tips-card-and-the-tips-app)); the Tips card waits for this card to be answered or skipped before it first comes.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| `voice` while no bar has said hello to agentd (`bombadil ask voice` with the bar not running) | `No bar is open to show the voice card.` | `src/bombadil/voice.py` (`word`, `ask`) |
| A name of more than three words | The hint turns red and reads `A name is up to three words`, and the card stays. Changing the text clears it | `shell/PersonaCard.qml` (`answer`) |
| A name that the card let through and agentd refuses | An error line, `Names are one to three words of letters, 24 characters at most.`, and the card is asked again. Nothing is saved | `src/bombadil/voice.py` (`_answer`, `_reject`), `src/bombadil/persona.py` (`clean_name`) |
| `Esc`, or a prompt sent while the card is up | The card folds and the defaults agentd saved when it asked stay: no name, the `merry` voice. Nothing is lost, and the card is not asked again | `shell/PillState.qml` (`submit`, `personaSkip`), `src/bombadil/voice.py` (`_skip`) |
| Another bar answers first, or two screens | The card folds on every bar. It and the greeting show on the screen that had the focus | `src/bombadil/voice.py` (`_fold`), `shell/shell.qml` (`cardOn`, `welcomeOn`) |
| The bar loses agentd while the card is up | The card goes from the bar. The first card is asked again when a bar says hello to the same agentd. A card from the word `voice` is not kept, and an agentd that restarted does not ask the first card again, because `persona.toml` is already there | `shell/PillState.qml` (`lost`), `src/bombadil/voice.py` (`on_disconnect`, `_bar`, `due`) |
| A line, a turn, an error or a full-screen window holds the pill when a greeting arrives | The greeting is dropped and nothing is queued. A boot line is tried again at the next return; a return line is built again at the next break | `shell/PillState.qml` (`_welcome`), `src/bombadil/voice.py` (`_presence`) |
| The greeting arrives over a picture the person asked for | It stays until the picture goes, because the line's timer sleeps while a picture stays (read from the code; no test covers it) | `shell/StatusLine.qml`, `shell/PillState.qml` (`welcomeDone`) |
| No time zone is set | No `Good morning`, `Late one` or `Good night`: the boot line opens with `Welcome` and the goodbye with `See you`, at any hour | `src/bombadil/greet.py` (`tz_set`) |
| `greet = false` in `persona.toml` | No hello, boot line or welcome back, except one about something that failed or was put back. The goodbye is Plain's | `src/bombadil/greet.py` (`build`, `goodbye`) |
| The person is back within 30 minutes, or nothing happened while they were away | No line | `src/bombadil/voice.py` (`_back`), `src/bombadil/greet.py` (`build`) |
| A `restart` the person asked for | The boot after it says nothing, and the note is used up. A restart that failed removes the note | `src/bombadil/voice.py` (`note_restart`, `forget_restart`) |
| agentd restarts after the login's line was said | Nothing is said again: the mark in the runtime directory outlives agentd and is emptied by a reboot or by the next login | `src/bombadil/voice.py` (`_boot_open`, `_mark`) |
| No look for updates has run yet (on battery, or on the live stick), so there is no `/var/lib/bombadil/updates.json` | No line says that updates are waiting | `src/bombadil/greet_sources.py` (`updates`), `src/bombadil/paths.py` (`updates_file`) |
| A shutdown while a coding session works | The session is named without a count (`batch stops and waits for you.`), because no session reports its progress | `src/bombadil/voice.py` (`_stopping`) |
| `persona.toml` is broken, or `lines.toml` is missing | A broken file takes its defaults field by field and agentd goes on. With no `lines.toml` nothing is said, and a shutdown keeps the launcher's own words | `src/bombadil/persona.py` (`load`), `src/bombadil/greet.py` (`lines`) |

Tests: `tests/test_voice.py` (agentd and the voice over real sockets and a clock the test moves: the card, the first hello, the boot line, a return, the goodbye and the restart note), `tests/test_greet.py` and `tests/test_greet_sources.py` (the words, the ranking, the limit of 100 characters and the facts), `tests/test_persona.py` (the file and the rules for a name), `tests/test_persona_card_qml.py` and `tests/test_welcome_qml.py` (the card and the `welcome` mode, offscreen), `tests/test_voice_launcher.py`, `tests/test_voice_narrate.py`, `tests/test_voice_providers.py` and `tests/test_voice_watch.py` (the word `voice`, the line `Changing how I talk to you`, the system prompt and the history) and step 0 of the headless desktop test (`tests/desktop/driver.py`: the card up with the keyboard on it, `Enter` saving the name, the first hello shown and logged as a boot row, `voice` reopening the card, and `Down` then `Enter` choosing Plain). Nothing checks that Hyprland delivers idle events to the two idle monitors, or that the goodbye is drawn before the power goes ([the known gaps](../architecture/voice.md#known-gaps)).

## 20. A message, a reply and the press

**The person wants** to hear that someone wrote to them in Slack or in a web page, to answer in their own words without opening the service, and to be the one who presses Send. A ticket in a work tool is the same, made by asking.

```mermaid
sequenceDiagram
    actor U as person
    participant C as connection service
    participant A as agentd
    participant P as the pill
    participant K as the message card
    C-->>A: push message, for the person, unread
    A-->>P: notice, Priya Shah in a channel: Legal just signed off, with Reply and Open
    U->>P: press Reply
    P->>A: notice_action, reply
    A-->>K: card, the conversation and an empty box
    U->>K: type the answer
    K->>A: proposal edit, then shown
    A-->>K: proposal, ready
    U->>K: press Send
    K->>A: press, with the proposal id and the fingerprint
    A->>C: perform, once
    C-->>A: receipt
    A-->>P: notice, the receipt, with Open in Slack
```

The service that holds the keys, the browser service, the proposals and the press, and the three kinds of card are described in [Messages and connections](../architecture/connect.md), and the messages between the bar, agentd and the service are in [the connection contract](../CONNECT.md); this flow is the person's side of them. It is partly shipped: all of it is code on `main`, run against a stand-in for Slack, a fake work-tool server and a scripted model. No real Slack workspace and no real work-tool server has been tried, and no real model has used the agent's tools, so the lines below are what the code does, not what a real workspace has been seen to say.

1. A message comes. The service pushes it and agentd, which watches the service's socket (`Watch`), says it as a notice when it is for the person (a direct or group message, a mention in a channel, or a reply in a conversation the person has written in), is unread, is dated within 2 minutes of the time it is pushed and was not said before. A message that is read, or older (a backfill after a reconnect), waits on the unread list (step 8). The notice is one line above the pill, in Mail's stack ([flow 15](#15-mail)): the sender, where it was said, a colon and the message cut at 100 characters, `Priya Shah in #launch: Legal just signed off. Can we lock the 14th…`, or `Priya Shah: …` for a direct message. Its chips are `Reply` and `Open`, and it goes after 60 s. A later message in the same conversation takes that line's place, so a busy conversation is one line. The words are another person's: they are made plain (no control or direction-flipping characters) before they are drawn.
2. A web page's notification is the same line. The bar's own notification server (`shell/Notifications.qml`) owns the session's notification name, and the image has no `mako`. It hands every notification, from a browser tab or from any program, to agentd, which says it as `Priya Shah: Legal just signed off`: the summary first, a colon and the body (cut at 60 and 100 characters), or `Teams: Legal just signed off` when there is only one of the two. Another program's words never read as Bombadil's own. The chips are `Reply` and `Open` again, and the line goes after 10 s (30 s for a critical one). At most one line for each app in 2 s: five notifications from one chat are one line, the last, with `+4`, and the four before it are closed in the bar. A notification with no words says nothing. `Open` brings the page that sent it forward (the notification's own default action; when it has none, `Open` puts it away). A line that ends with no `Reply` closes its notification in the bar.
3. `Reply` opens the card. The press is `notice_action`, the person's own and not an agent's (`_persons`), and it runs once. agentd makes a draft of the person's own for that message, empty (or goes back to the one already open for the same place), asks the service for the conversation, and draws a card from it, or from the one message that was pushed when the service cannot be asked. It tells the service the person looked, so the message leaves the unread list. The card comes above the pill, in a picture's place and on the one screen the person is on: the last six messages of the conversation, oldest first with the unread ones marked, a box to reply in, `Open in Slack` when the message has a page, and the button `Send`, dim. Because the person pressed `Reply`, the card that comes within 8 s takes the keyboard, with the cursor in the box, also when it goes back to a draft the agent wrote ([keys and timings](keys-and-timings.md#a-message-or-task-card)); a card that arrives on its own asks for nothing. `Open` on a message opens its page in the browser panel ([flow 9](#9-the-browser-panel-and-a-link-from-the-terminal)) when the service gave one, and the card when it did not. For a notification `Reply` is a card with a box too, titled `Priya Shah in Teams`, holding the notification's words and one button, `Copy and open` (step 5).
4. The person types. The box is plain text, and `Enter` is a new line, never a send. After 150 ms with no key the words go to agentd as the draft. agentd works out a fingerprint of them and the warnings that go with them, and when the card says it has drawn exactly those words (200 ms after the last key) it says the draft is ready. Then the button gets an orange ring with `Yours: Send` beside it, 300 ms after it could first be pressed. Changing one word takes the ring away until the card has drawn the changed words and agentd has said so. The warnings are on the card, above the button: a reply that would notify the whole channel (`This notifies everyone in the channel (@channel). Check you mean to before you press Send.`), a conversation the person has not heard from or written in for 14 days (`You have not heard from or posted in this conversation lately. Check it is the right place before you press Send.`) and a reply over 3000 characters, which Slack would not take in one message.
5. The press. A click, or `Enter` or `Space` on the focused button, and only while the button is lit. The card sends `press` with the proposal's id and the fingerprint agentd last gave for the words on the screen. `Outbox.press` refuses a sender it cannot name and any process inside an agent's turn, writes one row to `presses.jsonl` (never any words), and lets the proposal go only when it is open, is not empty, and the fingerprint the card sent, the one agentd holds and the one the card said it drew are the same. The proposal is then `sending`, the button is dim, and the service is asked to post once, with the person's own Slack key, which only the service holds. agentd waits at most 25 s for the service to say that it is done, and 90 s in all. Nothing retries it. On a notification's card nothing is sent: `Copy and open` puts the words in the box on the clipboard (4000 characters at most) and brings the page that sent the notification forward, so that the person pastes and sends them there. It takes one press in 1.5 s.
6. The receipt is a notice, `Posted in #launch · 11:04` or `Replied to Priya Shah in a direct message · 11:04`, in the `done` tone for 120 s, with `Open in Slack` when Slack gave the post's address. The card shows that it was sent. The agent's next turn is told, in fixed words with no name and no message in them, that the person pressed Send on its reply.
7. When nobody can say whether it went (the service was asked and then said nothing, or said it cannot tell), the notice is red and stays: `I can't tell whether that went. Look in Slack before you press Send again.` The card's button stays dim and a tick, `I looked in Slack`, appears beside it. When the person ticks it, the next press goes with `again`. Nothing else ever does.
8. The lists. `slack`, `messages`, `unread` and `what did i miss`, alone or after `show` or `open`, answer with no model ([flow 11](#11-the-launcher-words-and-completing-with-tab)): the line reads `Looking at your messages`, then `Showing your unread messages.`, and a list card, `Unread messages`, shows up to 12 rows, newest first, each with who and where, a preview, a time and a mark when it is unread. A click on a row, or `Enter` or `Space` on it, opens that message's card as in step 3, with the cursor in the box. When 20 or more answers have come in its thread since, the card is of the last one. With none the line reads `Nothing unread right now.`; a connection that could not be read is named under the list.
9. A ticket made by asking. `make a Linear ticket for the login timeout` is no launcher word, so it is a turn for the agent ([flow 3](#3-asking-for-something)). The agent has six tools for connections (read the unread messages, read one conversation, read the tasks that wait on the person, read the calendar, say what is connected, and `propose`) and none that sends. It asks `connections` what is connected and which boxes a task has in each tool (a title and a description, say), then calls `propose` with the kind `task_create`, the target `linear` and its words for each box. agentd asks the service whether the target is real, makes a proposal marked as the agent's, and draws a task card: the tool's name, the boxes with the agent's words in them, and one button, `Create`, dim until the card has drawn what the boxes hold. The notice `New task for Linear is ready. Sending is yours.` has the chip `Open`, which puts the card back, and no time: it stays until the task is sent or put away. The first time agentd ever puts the agent's words on a card the notice adds `I never press Send for you. Change anything in it first if you like.` (kept in `told.json`, so it is said once on a computer). The card takes no keys: the person clicks in a box to write in it, and may change any box. When the turn read other people's words first (a message, a task, a mail, a page or the screen) and some of the words in the boxes are not ones the person typed, the card warns above the button: `I wrote this after reading messages other people sent, and these are not words you typed. Read it before you press Send.` The person presses `Create`, with `Yours: Create` beside it, and it goes as in steps 5 to 7: the receipt reads `Created LIN-42 in Linear`, with `Open in Linear` when the tool gave an address, and the `is ready` notice is taken away. A ticket that already waits on the person comes as a notice of its own, `Linear, assigned to you: Fix the login timeout`, with `Open` and `Comment`; `Comment` opens a task card whose button is `Comment`. What the four reading tools return is not kept in the turn's log: it reads `[messages, tasks and meetings not kept]` there.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The connection service is not running | No notice comes, because nothing is pushed. agentd looks for the socket again after 5 s, then 10 s, up to every 30 s, and says nothing. The word `unread` answers `Connections are not running yet.` in red, and a press on `Send` answers `Connections are not running yet. Nothing was sent.` with the words still in the box | `src/bombadil/connect/watch.py` (`Watch`, `DOWN`, `unread_list`), `src/bombadil/outbox.py` (`CONNECT_DOWN`) |
| Nothing is connected and the person says `unread` | `Nothing is connected yet. Say connect slack.` | `src/bombadil/connect/watch.py` (`NOTHING`, `unread_list`) |
| A message that is read, dated more than 2 minutes from when it is pushed, or already said | No notice. An unread one is on the list that `unread` opens | `src/bombadil/connect/watch.py` (`Says.new_message`) |
| The service cannot be asked for the conversation when `Reply` is pressed | The card is drawn from the one message that was pushed, with no earlier ones, and without the warning about a place the person has not written in, since nothing says what the conversation holds | `src/bombadil/connect/watch.py` (`_reply_context`) |
| A row of the list names a message the service no longer has | The line reads `I could not find that message any more.` | `src/bombadil/connect/watch.py` (`card_action`, `open_proposal`) |
| A message comes while the person is writing in a card | Its line comes above the pill and the card stays. So does it when a picture comes, or the list of messages or the day that a turn shows: the newest one is shown when the card is left with nothing unsent in it, or has gone, unless a new ask, `Esc` in the pill or a picture word that failed came first. A reply that was sent and a draft only the agent wrote hold nothing back. A picture the person asks for by a word from the pill (`how am i connected`) is there at once, and the reply is a draft; over words for `Copy and open`, which are kept nowhere else, and while a press is out it waits too. Another card that takes its place does so only after the words typed were sent to agentd as a draft, and a draft with words in it is kept | `shell/PillState.qml` (`composing`, `writing`, `_waiting`, `_drawing`), `src/bombadil/proposals.py` |
| `Esc` or `×` with words in the box | The card goes. An empty draft is discarded with it. One with words in it is kept by agentd, and `Reply` on the same message brings it back with its words | `shell/PillState.qml` (`dismissCard`), `src/bombadil/connect/watch.py` (`open_proposal`) |
| A press comes from inside an agent's turn | `That press came from inside an agent's turn, and sending is yours. If this is your own window, close it and open it again from the pill. Nothing was sent.` The service refuses it too | `src/bombadil/outbox.py` (`Outbox._press`) |
| The words changed between the draw and the press, or the draft was put away | `That is not what the card showed. Nothing was sent.`, `That was put away. Nothing was sent.` or `There is nothing in it to send yet. Nothing was sent.` The button is dim from the first change, so a press can only be for words the card has drawn | `src/bombadil/outbox.py` (`_perform_proposal`), `shell/Draft.qml` |
| The service says no (the message is gone, the person cannot post there) | Nothing was posted. The draft opens again with its words in the box and the service's own sentence under it, and the person may press again | `src/bombadil/outbox.py` (`_perform_connect`), `src/bombadil/proposals.py` (`reopen`) |
| The service takes the post and does not say whether it went | The red notice of step 7 and the tick. Nothing retries | `src/bombadil/outbox.py` (`UNKNOWN_LINE`, `_unknown_connect`), `src/bombadil/connect/watch.py` (`Says.pressed`) |
| agentd stops in the middle of a press | When it starts again it says `I can't tell whether your reply in #launch went when I restarted. Look there before you press again.` The card asks for the tick before another press | `src/bombadil/agentd.py` (`_say_recovered`), `src/bombadil/proposals.py` (`recovered`) |
| `Copy and open` with no `wl-copy`, or when it fails | `I could not copy that. Your words are still in the box.` No page comes forward, because the person would paste nothing | `src/bombadil/agentd.py` (`_card_action`), `src/bombadil/notifications.py` (`copy_text`) |
| The app that sent a notification no longer holds it (it was closed, or the bar restarted) | `The app that sent that is not holding it any more.` | `src/bombadil/notifications.py` (`Notifier.copy_open`) |
| The agent proposes to a target the service does not know, to a tool that is not connected, or with a box the tool does not have | The tool call fails with a sentence, such as `Linear is not connected, so there is nowhere to send that. Say connect linear.`, and nothing is drawn | `src/bombadil/connect/watch.py` (`_task_context`), `src/bombadil/connect/tools.py` (`Broker._propose`) |
| The agent calls a connection tool after its turn is over | `That turn is over, so connections stay as they are.` | `src/bombadil/agentd.py` (`_connect_tool`) |

Tests: `tests/test_connect_watch.py` (the notices and cards that come of each push, press, word and card button, on `Says` and on the wire), `tests/test_notifications.py` (the line of a notification, the burst, `Reply`, `Open` and `Copy and open`, with the bar's side as a list of messages), `tests/test_proposals.py` and `tests/test_outbox.py` (the draft, its fingerprint and warnings, and a press that is for the words the card showed and goes once), `tests/test_connect_tools.py` and `tests/test_agentd_connect.py` (the agent's six tools through a real agentd), `tests/test_connect_e2e.py` (the real service on its fake engine behind a real agentd), `tests/test_connect_cards_qml.py` (the faces of the cards, offscreen) and step 31 of the headless desktop test (`tests/desktop/driver.py`: a notification posted on the bus, `Reply` clicked, the words typed and `Send` clicked with a real pointer and keys, a second click that sends nothing more, the words `unread` and `connections`, and the agent's draft arriving as a card that sends nothing). Nothing checks a real Slack workspace, a real work-tool server or a notification from a real browser.

## 21. Connecting a service

**The person wants** Bombadil to read what waits for them in Slack or in a work tool, to be the one who allows it, and to be able to take it away again. A calendar is connected in its own way, by its private link ([flow 27](#27-connecting-a-calendar)).

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant C as connection service
    participant B as browser service
    U->>P: connect slack
    P->>A: prompt, a launcher word, answered at once
    A->>C: add_connection, slack
    A-->>P: notice, Setting up Slack., with Cancel
    A->>B: open Slack's page to make the app
    A-->>P: notice, I've opened Slack's page to make the app. Press Create.
    U->>B: press Create, Generate, Install and Allow
    B->>C: each token, read off the page and stored
    A-->>P: notice, Slack is connected to the workspace
```

[Messages and connections](../architecture/connect.md) says how the service, its keys and the setup recipe are built, and [the connection contract](../CONNECT.md) has the messages. Like flow 20 this is partly shipped: Slack's setup was run against pages that imitate Slack's, and a work tool's against a fake server and sign-in page, so nothing here has been seen on a real service.

1. The words. `connect slack`, `connect linear`, `connect notion`, `connect jira`, `connect todoist` and `connect clickup` are launcher words: exact, local and answered with no model ([flow 11](#11-the-launcher-words-and-completing-with-tab)). The line reads `Setting up Slack`. Anything more after the name (`connect slack to the launch channel`) is a sentence for the agent. A `Connect` button on a row of `Connected here` (step 4) does the same. Connecting is the person's own act: from a process inside an agent's turn agentd answers `Connecting a service is yours to do. It cannot be done from an agent's turn.`, and the service refuses it as well.
2. Slack. agentd asks the service for a connection (or picks up one that was begun and never finished), and a notice, `Setting up Slack.`, comes with a `Cancel` chip and no time. The browser panel opens on Slack's page for making an app, which is the person's own, private to their workspace and made from a manifest in the page's address ([flow 9](#9-the-browser-panel-and-a-link-from-the-terminal)). The notice reads what to do, one step at a time, replacing itself: `I've opened Slack's page to make the app. Press Create.`, then `The app is made. It needs a token to listen with: press Generate Token and Scopes under App-Level Tokens, name it anything, add the scope connections:write and press Generate.`, then `I have the first token and stored it. Now press Install to Workspace.`, `Slack asks you to confirm. Press Allow.` and `I have the second token and stored it.` On the page an orange ring and a label, `Yours: Create`, `Yours: Generate Token`, `Yours: Install`, `Yours: Allow`, mark what to press. The person presses every one: the half of the browser service that walks this setup never clicks, types or navigates, and the agent's [hands](#38-the-machine-works-in-the-browser-and-the-person-takes-the-wheel), which can, are refused while it runs (`Slack is being connected in the browser just now, so the hands stay off it.`). It reads each token off the page and hands it to the connection service, so that no token passes through the pill, a card, a log or the model. The tokens may come in either order, and what the notice asks for next is whichever is still missing. At the end the notice reads `Slack is connected to “Acme”.` for 30 s and the pointer goes. The whole walk takes at most 15 minutes.
3. A work tool. agentd asks the service for the connection, the browser panel opens on the tool's own sign-in page, and the line reads `Opening Linear's page. Allow Bombadil there.` A notice, `Allow Bombadil on Linear's page.`, has the chip `Open the page`, which opens the page again, and stays for 10 minutes. The person has 15 minutes to come back. When the tool is allowed the notice is replaced by `Linear is connected.` for 20 s; `Linear is already connected.` when it was. A refusal on the tool's page leaves the connection blocked and the warning of step 6.
4. `Connected here`. `connections`, `connected`, `whats connected` and `what is connected` open a list card with a row for each mail account, the Slack app, each work tool and each calendar: its name, what it reads (`Issues assigned to you.` for Linear, `Your events, looked at every 15 minutes.` for a calendar), a mark for its state and `Disconnect`, and a quiet row with `Connect` for each service that is not connected yet, and for `Calendar` also while a calendar that was connected has stopped working. The line reads `Opening Connected here`, then `Showing what is connected.`, and the card's own sentence is `This is what I read for you. Disconnect any of it and I stop at once.` An open card is drawn again when a connection changes.
5. `Disconnect` takes one away: the line reads `Disconnected Slack in Acme. I no longer read it.`, the service deletes the keys it held and stops reading. It does not tell Slack or the tool that the grant is over; that is done on their side.
6. When a connection stops working (Slack no longer accepts the key, or a tool wants the person again) agentd says it once for each state, as a red notice that stays for 10 minutes: `Slack in Acme: <the service's note>`, or `Slack in Acme is not working.` and `is blocked.` with no note. The chip is `Show`, which opens `Connected here`. The notice goes when the connection is working again. A calendar that hides its private link is not in trouble, and gives no such notice ([flow 27](#27-connecting-a-calendar)).
7. `Cancel` on the setup notice, or `stop` or `cancel` typed, ends a Slack setup within a second: the notice reads `Setup stopped.` for 20 s, the pointer goes, and a connection that had not got as far as working is taken away.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The connection service is not running | `connect slack` ends in a red line, `Connections are not running yet.` `Connected here` lists the mail accounts only, with `Connections are not running yet. Only mail is listed.` under the card, or the red line when there is none | `src/bombadil/connect/watch.py` (`connect_service`, `connected_list`, `said`) |
| The service takes the request and does not answer in 20 s | `Connections did not answer in time. It may still have done that, so look at Connected here before trying again.` | `src/bombadil/connect/watch.py` (`said`, `SILENT`) |
| `connect slack` is said while a setup runs | `Setting up Slack is already under way.` One setup at a time | `src/bombadil/connect/watch.py` (`_slack`) |
| The page never shows what the setup waits for | The notice says what it is looking for (`Look for Install to Workspace on the page.`) and goes on waiting. When the time is up it ends in red: `I did not see the first token, so I stopped. Say connect Slack to try again.`, with `The first token is stored.` or `Both tokens are stored.` in front when they are | `src/bombadil/connect/slack_setup.py` (`_until`, `_gave_up`, `_where`) |
| Slack's workspace wants an administrator to approve apps | The notice reads `Your Slack workspace needs an administrator to approve this app before it can be installed. Ask them to approve it, then connect Slack again.` The first token stays stored. `connect slack` again opens Slack's list of apps, says `Your Slack apps are open. Open the one called Bombadil and I'll go on from there.` and goes on from the app the person opens | `src/bombadil/connect/slack_setup.py` (`_wall_up`, `_resume`) |
| The person closes the tab, or the browser service is not running | The setup ends in red with its own sentence, and the pointer goes | `src/bombadil/connect/slack_setup.py` (`run_setup`) |
| The notice was put away or pushed off by newer ones while a setup runs | The next step is drawn again, with a `Cancel` that still works | `src/bombadil/connect/watch.py` (`_progress`) |
| Slack takes the tokens and then does not accept the connection | `Slack would not take the connection.`, with the service's note in quotes when it gave one | `src/bombadil/connect/slack_setup.py` (`_finish`) |
| `connect linear` when the service cannot start the sign-in | The service's own sentence, or `Linear would not start. Try again in a moment.` | `src/bombadil/connect/watch.py` (`connect_service`) |
| `Disconnect` fails | A red line with the service's sentence; the row stays | `src/bombadil/connect/watch.py` (`disconnect`, `card_action`) |

Tests: `tests/test_connect_watch.py` (the words, the setup notices, `Cancel`, and `Connected here`), `tests/test_slack_setup.py` (the recipe, run as agentd runs it, against pages that imitate Slack's in a real headless Chromium where one starts, and against a fake debugging port), `tests/test_browserd.py` (the browser service), `tests/test_connect_mcp.py` (a work tool's sign-in and calls, against a server and a sign-in provider written for the test), `tests/test_launcher.py` and `tests/test_apps.py` (the words, and the app names they keep). Nothing here has met Slack's real pages or a real work-tool server.

## 22. Keeping a widget on the desk, and the Widgets card

**The person wants** a widget to stay on the desk when nothing is wrong, or to see every widget and say for each one whether it stays, comes up only when it has something to say, or is put away, in words or with a few presses and with no model asked.

The desk ships quiet: at rest it is the wallpaper and the pill, apart from the Tips card in a new person's first week ([flow 24](#24-the-tips-card-and-the-tips-app)). A widget is in one of three states, and the choice is kept in `desk.toml` (`kept` and `hidden`), outside every restore point, so a reboot and an undo leave it as it was. Only a widget with a calm face, one that has something true to show while nothing is happening, can be kept, and on `main` that is `Machine` and `Tips`. The `Tips` card is up in a new person's first week anyway, `keep tips` keeps it after that, and `show tips` opens the Tips app and not the desk ([flow 24](#24-the-tips-card-and-the-tips-app)). How the desk decides is in [your desk](../architecture/desk.md#your-desk-keep-when-needed-off), and why it is built this way in [Tips, and the desk after boot](../design/tips-and-desk-defaults-brief.md#shaping-your-desk).

| State | The card's name | What it means | In `desk.toml` |
|---|---|---|---|
| `keep` | `Keep` | On the desk at rest, after every boot | `kept` |
| `needed` | `When needed` | The default: there only while it has something to say | in neither list |
| `off` | `Off` | Put away: not on the desk, and it does not raise itself either | `hidden` |

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd and Desk
    participant V as vitals.py
    participant K as the desk in the bar
    participant W as the Widgets card
    U->>P: keep machine
    P->>A: prompt, a launcher word
    A->>A: Desk.apply keep, desk.toml saved
    A-->>P: event local, Machine stays on the desk.
    A-->>K: desk message with kept
    A->>V: keep, and sample
    V-->>A: machine message, calm
    A-->>K: the card on the right rail
    U->>P: widgets
    P->>A: prompt, a launcher word
    A-->>K: widgets message, op open
    K->>W: open, and the pill takes the keyboard
    U->>W: press Off on Machine
    W->>K: setWidget machine off
    K->>A: desk message, op set
    A-->>K: desk message with hidden, and the line Put Machine away.
```

1. The person types `keep machine` (also `keep the machine`, `keep machine on the desk` and `keep machine on my desk`). The line reads `Keeping Machine on the desk`, then `Machine stays on the desk.` No model is asked: `Desk.apply` answers the word and saves `kept = ["machine"]`. Said again it answers `Machine is already kept on the desk.`; a Machine that was put away is back, and one folded by hand is unfolded (`Unfolded Machine.`).
2. agentd tells `Vitals` that Machine is kept, and the card comes up on the right rail. A machine that agentd was already looking at shows it at once; after Machine was put away, or just after the bar connected, the card waits for a second sample, a second later, because the processor's share and the network rates need two reads, and it is never drawn half-known. The card reads `The machine is fine`. Memory, Disk and Processor are meters (the Processor row says the heat) and Network is plain text, `↓ 1 MB/s   ↑ 40 kB/s`, all in the `you` tone and with no dot. Memory is one meter and not the stack of who holds it. Folded under a window or on a narrow screen it is a strip, which names the reading nearest its line (`heat 60°`, `memory 40%`).
3. A calm card says almost nothing. A meter moves in steps of five points, the processor's share in fifths, heat in fives, and a rate is shown to one figure and reads `0 B/s` under 10 kB/s. A figure changes only when the reading is clearly in the next step, so a wobble between two does not redraw the card, and the sample is the cheap one, every 5 seconds.
4. When memory, the disk or heat crosses its line, the card becomes the card it always was: the sentence says why, memory is the stack, the strip has its amber dot and the samples come every second. It waits for the usual three samples in a row, so a spike does not flicker it, and is calm again once the reading has been back under its lower mark for long enough. `show machine` or `how's the machine` raises the live card for 30 seconds ([flow 12](#12-the-desk-being-asked-for)).
5. `hide machine` on a kept Machine is a step and not a leap: `Machine is no longer kept. It still comes up when something needs a look.` The card goes unless a line is crossed. A second `hide machine` answers `Put Machine away.`, and then its warnings stop too. `show machine` answers `Here is the machine. It is back on the desk.`, and Machine is not kept.
6. The person types `widgets` (also `my widgets` and `the widgets`, and both after `show` or `open`). The line reads `Opening the widgets`, then `Here are the widgets.` The AI card, if it was up, goes away, the pill takes the keyboard, and the Widgets card rises above the pill in the AI card's shape: 360 px wide, a title `Widgets` with a small `×`, one row for each widget agentd lists, and `Reset the desk` at the foot. A row has the widget's name and a three-part control (`Keep`, `When needed`, `Off`) on its first line and the question the widget answers under them. The picture above the pill steps aside while the card is up.

   | Row | The question | The parts it takes |
   |---|---|---|
   | `Now` | What is it doing, and why? | `When needed`, `Off` |
   | `Watching` | What is it keeping an eye on? | `When needed`, `Off` |
   | `Needs you` | What is waiting for me? | `When needed` only: it is the one place two sessions' requests can be answered together, so it cannot be put away |
   | `Away` | What happened while I was gone? | `When needed`, `Off` |
   | `Machine` | Is the machine in trouble? | `Keep`, `When needed`, `Off` |
   | `Tips` | What can I ask it to do? | `Keep`, `When needed`, `Off` |

   `Alive` has no row, because it has no face yet. The part the desk says the widget is in is raised, the others are muted and brighten under the pointer, and a part the widget cannot take is faint and does nothing. Nothing on the card is orange: orange is the machine acting, and this is the person choosing.
7. A press on a part sends `desk` with `op: set` and the state, and the bar changes nothing itself: agentd saves `desk.toml`, sends the new `desk` message and says one sentence on the line above the pill, because a press has no gesture to show what it did. The raised part moves when that message arrives. `Keep` answers `Machine stays on the desk.`, `Off` answers `Put Machine away.` even from `Keep` (the card's `Off` is the leap that the word `hide` takes in two steps), and `When needed` answers `Machine is no longer kept. It still comes up when something needs a look.` from `Keep` and `Put Machine on the desk.` from `Off`. `Reset the desk` puts every widget, rail and place back as the desk ships (nothing kept, only `Alive` put away, nothing folded, the usual rails and order) and answers `The desk is back as it came.`, or `The desk is already as it came.` and saves nothing when it was. The screen the desk lives on stays.
8. The card takes no focus: the keyboard stays with the pill, so the keys are the pill's ([keys](keys-and-timings.md#on-the-widgets-card)). The first `Esc` puts the card away, even while a turn runs (a launcher word does not wait for a turn, so the card can be up during one), and a second stops the task on the line. Typing, an `Enter` that sends words, a tap on `Super`, a click elsewhere, a click on the stone (it opens the AI card) and the small `×` close it too. The pill's idle wait that gives the keyboard back does not run while the card is up. Nothing on the card is reached by `Tab`; the words `keep machine`, `hide machine` and `show machine` do the same from the keyboard.
9. The agent can do the same. A sentence that is not an exact word, such as `please keep machine on the desk`, reaches the agent, whose `desk` tool takes `keep`, `set` (with a `state`), `reset` and `widgets` beside its other operations, and only in a turn whose own words asked for the desk (`asked_for_desk`: the word `desk` or `widgets`, or `keep` followed at once by a widget's name). The line reads `Keeping Machine on the desk` while the call runs and claims no change, because a call can be refused. A press on the card reaches the next turn's prompt as `at the desk: Machine stays on the desk.`, as a card dragged to another place does

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| `keep watching`, `keep now`, `keep needs you` or `keep away` | Nothing changes and nothing is saved. The line says when the widget shows (`Watching shows only while something counts.`), or, for one that is put away, `Watching is put away. Say show watching to bring it back.` | `src/bombadil/desk.py` (`Desk._keep`, `Widget.quiet`) |
| `keep alive`, `keep machine?`, `widgets?` or a longer sentence | The words go to the agent. `Alive` has no row, so `keep alive` is not a launcher word, and a question is never an action | `src/bombadil/launcher.py` (`match`, `_widget_action`) |
| A part the widget cannot take, or the one it is already in | Nothing is sent. The first is faint, and the second is raised and has no hover | `shell/WidgetsCard.qml`, `shell/DeskState.qml` (`setWidget`) |
| The agent puts `Needs you` away, or keeps a widget that has no calm face | Nothing changes on the desk. The line says what the agent tried (`Putting Needs you away`) and claims no change, and the tool's answer to the agent is `Needs you cannot be hidden.` or the sentence that says when the widget shows (`Now shows only while a turn has steps to follow.`) | `src/bombadil/desk.py` (`Desk._set`, `Desk._keep`), `src/bombadil/narrate.py` (`_os_tool`) |
| A second press before the answer | Two messages go. agentd answers the second as already so, and the card follows what agentd says | `shell/DeskState.qml` (`setWidget`) |
| A `desk` message reorders the rows between the press and the release | The press goes to the widget and the state that were under the pointer when it went down | `shell/WidgetsCard.qml` (`armedId`, `armedState`) |
| agentd is lost | The card closes, because a press would reach nobody, and a press sends nothing. A word typed meanwhile says `Not connected to the agent yet.` | `shell/DeskState.qml` (`lost`, `onConnectedChanged`), `shell/PillState.qml` (`submit`) |
| agentd has not sent the rows yet | `widgets` answers `Here are the widgets.` and the card draws nothing until the `desk` message with `widgets` arrives | `shell/WidgetsCard.qml` (`shown`), `shell/DeskState.qml` (`_applyDesk`) |
| A reading Machine needs is missing (no heat sensor, no disk) | The card comes up with what can be read: the Processor row has no heat, a rate that is not known yet is a dash | `src/bombadil/vitals.py` (`Vitals._calm_cpu_row`, `_calm_net_row`) |
| `desk.toml` cannot be written | The change holds until agentd stops and is not saved, so a restart brings back the earlier desk. The reason goes to standard error | `src/bombadil/desk.py` (`save`) |
| `desk.toml` lists a widget as kept and as put away, or keeps a widget that has no calm face, or has no `kept` line | Of kept and put away, put away wins. A widget with no calm face is not kept. A file from before keeping, with no `kept` line, keeps nothing | `src/bombadil/desk.py` (`Desk.load`) |

Tests: `tests/test_desk_keep.py` (keep, set and reset, the file, a hand-edited `kept`, and a random run of every operation that must leave a desk that saves and loads back the same), `tests/test_launcher_keep.py` (the words, and every sentence that stays the agent's), `tests/test_agentd_desk_keep.py` (a press over the real socket, the word `widgets`, the agent's tool and its gate, and a kept Machine sampled calm from the first bar), `tests/test_vitals_calm.py` (the calm card: rounding, no message for a wobble, the cost, a line crossed and back, asked and kept), `tests/test_widgets_card_qml.py` (the card drawn offscreen against a real `DeskState`), `tests/test_desk_qml.py` (what a press sends and refuses, a dropped socket, a kept Machine in its slot, calm to raised and back) and the `# 14. your desk` section of the headless desktop test (`tests/desktop/driver.py`: `widgets`, `keep machine` and `hide machine` typed into the real pill and answered by the real agentd, `desk.toml`, the card opening and `Esc` closing it, and a calm Machine message, injected because the vitals loop is off there, drawn on the right rail with no amber). What only Hyprland shows was not run: the close on a click elsewhere (the focus grab) and the keyboard handed back and taken again by a typed `widgets`. No test runs the vitals loop against a real `/proc` over hours, so how few messages a real idle machine sends comes from `tests/test_vitals_calm.py` on a scripted one.

## 23. Refresh from a newer image

**The person wants** a newer system on a computer that already has Bombadil, with their files, settings and sign-in where they were.

This is the other choice the installer offers when it finds Bombadil on the disk. It is built, and it is run from the USB stick by the same word and the same program as an install; an installed system has nothing that starts it ([flow 13](#13-install-to-disk) has the questions it shares).

```mermaid
sequenceDiagram
    actor U as person
    participant I as bombadil-install
    participant D as the disk
    U->>I: install, from a USB stick with a newer image
    I-->>U: the disks, one says Bombadil is on it
    U->>I: 1, Replace the system, keep my files and settings
    I-->>U: The disk's password, for an encrypted disk
    U->>I: the password, then the disk's name
    I->>D: rename @ and @snapshots aside, make @ and copy the image in
    I->>D: keep this computer's name, clock, networks, keys and the account's password
    I->>D: replace the boot files, last
    I-->>U: Installed. Take out the USB stick, then Restart.
```

1. The person starts the computer from the newer USB stick and says `install`, or runs `sudo bombadil-install`. The disk that has Bombadil says so in the list (`Bombadil is on it`, or `Bombadil is on it, encrypted`). After the person picks it, the program prints `Bombadil is already on /dev/<disk>.`, then `  1)  Replace the system, keep my files and settings` and `  2)  Erase the disk and start over`, and asks `Which? (1-2) `. The second goes on as [flow 13](#13-install-to-disk) does, with a new password, zone and name.
2. The first asks for the password of an encrypted disk, `The disk's password: `, not shown. An empty answer ends with `Error: a refresh needs the disk's password; nothing was changed`, and a wrong one with `Error: that password does not open <disk>`. A disk with no password asks nothing. No time zone and no name are asked: the disk's own are kept.
3. One line says what will happen: `This replaces the system on /dev/<disk> with a new one. Your files and settings stay, and the old system is kept for 14 days.` The person types the disk's name to go on (`To go on, type the disk's name (/dev/<disk>): `); anything else ends with `Error: That was not the disk's name; nothing was changed.`
4. Before it changes anything, the program reads the disk (`==> Looking at what is on /dev/<disk>`) and refuses one that is not a Bombadil disk of the layout it knows (the two partitions, `@`, `@home` and `@snapshots`, a home folder for `user`), one with Windows on it, and one without room for a second system beside the old one (10 GB free).
5. `==> Putting the old system aside` renames `@` to `@.before-refresh-<date>-<time>` and `@snapshots` beside it, makes the new `@` and marks it unfinished, and adds `@log` and `@pkg` when a disk from before them lacks them. `==> Copying the system (a few minutes)` copies the image in. `==> Keeping what belongs to this computer` carries over the networks, the name, the zone, the language, the keyboard, the machine id, the ssh host keys, lingering, the disk's key file and recovery key, and `user`'s password. It also writes `/var/lib/bombadil/refresh-<date>-<time>.txt`, a list of programs the old system had that the image does not. Nothing on `main` reads that list by itself.
6. The home folder is not touched: what is in it stays, and what the stick carries (a sign-in, a choice of AI, a desk, a name) never replaces what the home folder already has. The same steps as an install follow (`Setting up the system`, `Preparing the home folder`, `Bringing your things along`, `Adding the drivers this computer needs` where one is needed, `Setting up undo`), and `==> Making it start` replaces the old boot files last, so that until then the old system can be put straight back.
7. The program prints `Installed. Take out the USB stick, then Restart.` and asks `Take out the USB stick, then press Enter to restart. ` (with little memory, to restart first and take it out when the screen goes dark, as in [flow 13](#13-install-to-disk)). An encrypted disk asks for its password at GRUB's screen as before. The desk opens with the person's files, settings and sign-in where they were.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The refresh stops before the boot files are replaced | `The refresh stopped and put everything back: the system and the home folder on the disk are as they were.` | `packaging/bombadil/root/usr/bin/bombadil-install` (`cleanup`, `refresh_restore`) |
| It stops and cannot put the old system back | `The refresh stopped. The system that was on the disk is kept as @.before-refresh-<time> and the home folder was not touched; bombadil-rollback --device DISK refresh, from this stick, puts the old system back.` | `packaging/bombadil/root/usr/bin/bombadil-install` (`cleanup`) |
| It stops after the old boot files were replaced | `The refresh stopped after the old boot files were replaced, so the computer does not start yet. The home folder and the old system (@.before-refresh-<time>) are on the disk. Run the refresh again from this stick: it starts over from the old system.` The second run says `An earlier refresh stopped part way; starting it again from the system it put aside (@.before-refresh-<time>).` | `packaging/bombadil/root/usr/bin/bombadil-install` (`cleanup`, `refresh_open`) |
| Power is lost part-way | The half-made system holds a marker, `/var/lib/bombadil/install-incomplete`, so the next refresh knows it is half made and starts over from the old one; the old system is the one that `bombadil-rollback` puts back | `packaging/bombadil/root/usr/bin/bombadil-install` (`refresh_aside`, `kept_system`) |
| There is not room | `Error: There is not room on <disk> for a second system beside the old one (<n> GB free, 10 needed); nothing was changed` | `packaging/bombadil/root/usr/bin/bombadil-install` (`refresh_open`) |
| Windows is on the disk | `Error: Windows is on this disk; a refresh only works on a disk that holds Bombadil alone` | `packaging/bombadil/root/usr/bin/bombadil-install` (`refresh_open`) |
| The disk is not a Bombadil disk | `Error: <disk> is not a Bombadil disk: it has no @`, or `Error: The system on <disk> is not a Bombadil one this refresh can move aside; nothing was changed`, or `Error: There is no home folder on <disk> to keep` | `packaging/bombadil/root/usr/bin/bombadil-install` (`refresh_open`) |
| The disk's password is wrong or empty | `Error: that password does not open <disk>`, or `Error: a refresh needs the disk's password; nothing was changed` | `packaging/bombadil/root/usr/bin/bombadil-install` (`refresh_open`, `guided`) |
| The person wants the old system back | From the stick, with the disk unlocked when it is encrypted, `bombadil-rollback --device DEV refresh` puts the newest whole old system back and says `the system from before the refresh starts next time; the refreshed one is kept as @.after-refresh-<date>-<time>`. It refuses a system with no kernel (`the system from before the refresh has no kernel to start`) and a disk with none put aside (`no system from before a refresh on DEV`) | `packaging/bombadil/root/usr/bin/bombadil-rollback` |
| The old system is kept for 14 days | That is only the sentence in step 3. Nothing in `iso/`, `src/`, `bin/` or `share/` removes `@.before-refresh-<time>`, so it stays on the disk, with the room it takes, until it is deleted by hand | `packaging/bombadil/root/usr/bin/bombadil-install` (`guided`) |

## 24. The Tips card and the Tips app

**The person wants** to learn what they can ask for by seeing it done, and to try it with one press and their own Enter.

[Tips](../TIPS.md) is two things that share a table of tips (`share/tips/tips.toml`, 25 of them, of which 21 can be on the card): a card on the desk for the first week, and an app that plays each tip once. A tip is a sentence to say, with a still picture of what it makes. Nothing in either runs a tip: a press puts the words in the pill, and sending them is the person's.

```mermaid
sequenceDiagram
    actor U as person
    participant K as the Tips card
    participant A as agentd
    participant P as the pill
    participant T as the Tips app
    A-->>K: tips, present, the first tip not tried
    U->>K: press the button
    K->>A: summon, the tip's words
    A-->>P: summon, tip true
    U->>P: Enter, the words as they are
    P->>A: prompt
    A->>A: the tip is tried
    A-->>K: tips, the next tip, 12 s after the turn ends
    U->>K: press All tips
    K->>A: tips open, the tip's id
    A->>T: show the app, on that tip
    T->>A: tips list
    A-->>T: every tip this machine can back
```

1. The card comes in the first minutes. agentd says `tips` with a card once setup is ready and the person has not put Tips away, and the shell shows it the first time only when the desk is calm: no turn, no name card (the name card holds it back until it is answered or skipped), no recovery key card ([flow 37](#37-the-recovery-key-once)), and no ready, welcome or closing line on the pill. A person who typed during sign-in sees it when that turn's closing line has faded. After that it stays through turns and lines, and goes only when agentd, the person or setup says so. On the live stick every boot is a first boot, so the card comes each time.
2. The card is the top of the right rail, 300 by 290: the title `Tips`, a line that counts (`Start here · 1 of 6`), a still picture of the tip's result (the last frame of its scene, never playing), the tip's one line (`Say what you need. It gets made.`), and a button that reads exactly what to type (`Make me a ticketing app`) beside `All tips ›`. A tip whose words only make sense in the middle of a turn (`Esc`, `why`, `undo`) draws its keys or words as marks in the button's place, and the marks are not buttons. Nothing on the card is orange.
3. With the pointer over the card, `‹`, `›` and `×` fade in over `Theme.fast` (120 ms), and the wheel turns tips, one for a notch. A turn is asked of agentd, which sends the next card; the picture, the line and the button then crossfade over `Theme.normal` (200 ms). The card never turns on its own, has no timer and no dots, and runs nothing at rest.
4. The button puts the tip's words in the pill, with the cursor at the end, and sends nothing. The person edits and presses Enter, which is their own ask, or presses Esc to drop the words. Words the person had typed and not sent stay: a tip fills an empty pill only. Words an earlier tip's button put in, which nobody changed, are replaced by the next button's, so a second press is never silent. A tip whose words end in `…` (`In Tickets, add…`) puts in the words before the dots and a space.
5. A tip is tried when agentd sees, with no model, that the person did it: the words sent are the tip's own (a button's words count only when sent as they were), or a launcher word, a stop, a tool, a background job or a `!` command the tip teaches ran well. Showing a tip and pressing its button never count. Twelve seconds after the turn that tried a tip ends (`TIPS_TURN_AFTER`), and after the word when the tip is a launcher word with no turn, the card moves to the first tip not tried; a turn that starts before then defers it to its own end, so the card never changes under a turn.
6. A press on the title, the picture, `All tips ›` or the folded strip `tips` opens the Tips app, on that tip (on the one it was on, for the strip). So do the words `tips`, `the tips`, `open tips`, `show tips`, `what can you do`, `what can I ask` and `help` ([flow 11](#11-the-launcher-words-and-completing-with-tab)): the line says `Opening Tips`, then `Opened Tips.` The app is a window of 960 by 516 that slides in from its own drawer like any app, or comes forward when it is open.
7. In the app, the left is a small copy of the real screen (the pill, the line above it, windows and cards) that plays the chosen tip once, in six to eight seconds, and holds its last frame. Three captions of a few words sit under it, the one for the phase in front in the ink; under them are the tip's line, its button (or its marks) and `Replay`. The right is every tip this machine can back, in sections (`Start here`, `Work`, `Code`, `This machine`, and `New` after an update brought tips), each with its line and its words and a tick and `tried` for one that was. A tip this machine cannot back is not in the list, not even greyed.
8. The keys are the window's own and work while it has the keyboard: `Up` and `Down` choose the tip in front and play it from its start, `Space` (or `Replay`) plays it again, `Enter` (or the button) hides the window first and then puts the exact words in the pill and sends nothing, and `Esc` hides the window and puts nothing in the pill. A tip with only marks has no button and `Enter` does nothing. A click on a row chooses it. When the window comes forward it asks agentd for the list once more, unless a request is out or the list is younger than 1.5 s.
9. The first week ends after seven days on which the person typed in the pill, or when no Start-here tip is left untried; the card then goes, and `tips` still opens the app. `keep tips` (also `keep tips on the desk`, or Keep on the Widgets card) keeps the card after every boot, and it then turns through every tip that has a button for the card ([flow 22](#22-keeping-a-widget-on-the-desk-and-the-widgets-card)). `×` puts it away at once and says `Put Tips away. Say tips to see them again.`; `hide tips` on a kept card first only stops keeping it (`Tips is no longer kept. Say tips to open the app.`), and the next puts it away. The word `tips` never brings a card back: `keep tips` or the Widgets card does.
10. Under reduced motion the card's arrival, hover fade and turn are instant, and the app's stage is three stills, each the last frame of a phase with its caption, with nothing playing, so `Replay` and `Space` do nothing. The button and the list work as always.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| A window covers the card, or the screen is narrow | The card folds to a strip `tips`, muted and with no dot (150 ms out, 400 ms back), a screen narrower than 1016 px keeps it as a strip, and a full-screen window hides it. A press on the strip opens the app | `shell/DeskState.qml`, `shell/DeskStrips.qml` |
| The AI is not chosen or is signed out | No card, kept or not, so a kept card never sits over setup | `src/bombadil/tips.py` (`_present`), `shell/DeskState.qml` (`tipsWanted`) |
| The AI rests (out of plan, or paused) | The card neither comes nor goes, and the button still fills the pill: a tip needs agentd, not the AI, and what is sent waits in the queue ([flow 14](#14-the-ai-resting)) | `shell/DeskState.qml` (`tipsWanted`) |
| agentd is away | The card goes with the socket and comes back when agentd says it again. The app says `The agent is not answering` and `Tips come back as soon as it does.` and asks again every 2 s | `shell/DeskState.qml` (`lost`), `share/apps/tips/main.qml`, `share/apps/tips/app.py` |
| Tips is off (`BOMBADIL_TIPS=0`) or its table cannot be read | No card. The app says `No tips to show on this computer` and `Tips are switched off here, or their table could not be read.` | `src/bombadil/agentd.py`, `share/apps/tips/main.qml` |
| A tip this machine cannot back (an app that is not there, a gate that is not met, a name too long for a button) | It is in neither the card nor the app. An app's name over 18 characters or a project's over 24 is left out of the words, not cut | `src/bombadil/tips.py` (gates, placeholders) |
| The person pressed `×` and says `tips` | The app opens; the card stays away. It comes back by `keep tips` or the Widgets card | `src/bombadil/launcher.py` (`TIPS_COMMANDS`, `APP_WIDGETS`), `src/bombadil/desk.py` |
| `bring up tips`, `help me write a poem`, `what can you do about my disk` | Not Tips words: they go to the agent. Only the whole words open the app | `src/bombadil/launcher.py` (`match`) |
| A press on a tip that is no longer the card's, or on a tip with only marks | Nothing is sent and nothing moves | `shell/TipsCard.qml`, `shell/DeskState.qml` (`tipsTry`, `tipsOpen`) |
| A turn starts while the card is due to turn | It waits for the turn's end, so the card never changes under a turn | `src/bombadil/agentd.py` (`_tips_arm`, `_tips_turn`) |
| The words are in the pill and the person edits them | The edit makes them the person's own words. The tip is tried only when what is sent is the tip's own words, or the thing it teaches ran | `src/bombadil/tips.py`, `shell/PillState.qml` (`draftFor`) |

## 25. Steering the computer from a phone

**The person wants** to set up, test and build on this computer from a phone or another computer, with no one at it.

Remote control is Claude Code's own `claude remote-control`, kept alive for the person: it needs a terminal (it asks once whether to trust its folder and shows its link there), so Bombadil runs it in a detached `tmux` session and reads its screen (`src/bombadil/remote.py`). The pill's line holds the answers. There is no card and no screen of its own for it on `main`.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant R as bombadil remote
    participant T as tmux, bombadil-remote
    participant C as claude remote-control
    actor V as the phone, claude.ai/code
    U->>P: remote
    P->>R: start
    R->>T: new session in ~/Projects/remote
    T->>C: claude remote-control --name Bombadil on HOST
    R->>T: read the screen, once a second
    C-->>R: a link, or the trust question
    R-->>P: Remote control is on, with the link
    V->>C: pick the session, send a prompt
    C->>C: the hook: bombadil snapshot --hook
```

1. The person says `remote` in the pill (also `remote control`, `start remote control`, `remote session` and `start a remote session`), or runs `bombadil remote` in a terminal. The line reads `Starting remote control`. The pill is not held: agentd runs the action beside its reader, and a `stop` typed meanwhile is read at once.
2. It needs Claude Code and `tmux`. It makes `~/Projects/remote`, an empty folder, with a `.claude/settings.json` that turns permission questions off (the person is on another device, and the agent has the whole computer in Bombadil anyway) and takes a restore point before every prompt. Settings already there are never replaced. `bombadil remote start FOLDER` runs it in another folder, which it leaves exactly as it is.
3. It starts `claude remote-control --name "Bombadil on <computer name>"` in a `tmux` session `bombadil-remote` of 110 by 30, on a `tmux` server of its own and in scopes of its own, so that restarting whatever started it does not take the session down, and so that Bombadil knows its sessions from the person ([who a remote session is](../architecture/installed-os.md#who-a-remote-session-is)). It reads the screen once a second for up to 25 s.
4. When Claude asks whether to trust the folder, Bombadil answers `y` only for the folder it made, and only while the folder holds nothing but the settings it wrote: it waits 0.4 s after seeing the question, answers at most five times, and waits for the screen to redraw between two answers. For any other folder, or one that holds a project, it stops and leaves the question to the person: `Claude asks whether to trust <folder>. Run `bombadil remote show`, answer y once, then press Ctrl-b and d to leave it running.`
5. With the link on the screen the line reads `Remote control is on. Open claude.ai/code or the Claude app and pick “Bombadil on <computer name>”. Link: <link>`. With no link after 25 s it reads `Remote control is starting. Run `bombadil remote show` to watch it, or `bombadil remote url` for the link once it is up. In claude.ai/code pick “Bombadil on <computer name>”.`, which is not a failure. Saying `remote` again when it is on says the first line again and starts nothing.
6. On the phone the person opens claude.ai/code or the Claude app, picks `Bombadil on <computer name>` and sends prompts. Each runs in the folder with no permission questions. Before each, a restore point is taken, `turn: remote: <the first 60 characters of the prompt>`, through `bombadil snapshot --hook`, and it starts a new undo history as a turn from the pill does, so `undo` in the pill takes back what the remote session did to the system, one prompt at a time, after saying that the point is a remote session's ([flow 7](#7-undo)); its files stay, since no restore points of home are taken for it. Where no restore points are kept (the USB stick) the prompt runs all the same and `bombadil snapshot` prints nothing and exits 0. It prints `no restore point: <reason>` to its error output only when taking the restore point fails, and it never fails the prompt either way.
7. In a terminal, `bombadil remote status` says whether it is on, `bombadil remote url` prints the link, `bombadil remote show` attaches to the session (Ctrl-b then d leaves it running), and `bombadil remote stop` ends it (`Remote control is off.`).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| Claude Code is not installed | In red: `Claude Code is not installed on this computer.` | `src/bombadil/remote.py` (`start`) |
| `tmux` is not installed | In red: `tmux is not installed, and remote control needs it.` | `src/bombadil/remote.py` (`NO_TMUX`) |
| Not signed in, or an API key | `Sign in to Claude first: run `claude auth login` in a terminal, then try again. Remote control is part of Claude Code, so it needs a claude.ai account (an API key does not work) whichever AI you use, and your AI stays as it is.` | `src/bombadil/remote.py` (`SIGN_IN`, `PROBLEMS`) |
| The organisation has turned it off | `Remote control is turned off for your organization. An owner can turn it on at claude.ai/admin-settings/claude-code.` | `src/bombadil/remote.py` (`PROBLEMS`) |
| No network | `Claude could not be reached. Check the Wi-Fi, then try again.` | `src/bombadil/remote.py` (`PROBLEMS`) |
| The trust question is not the one Bombadil answers, or is not answered after five tries | `Claude asks whether to trust <folder>. Run `bombadil remote show`, answer y once, then press Ctrl-b and d to leave it running.` When Claude says `Workspace not trusted` instead of asking, `Claude does not trust that folder yet. Run `bombadil remote show`, answer y once, then press Ctrl-b and d.` | `src/bombadil/remote.py` (`trust_words`, `ANSWER_TRIES`, `PROBLEMS`) |
| The program stops for a reason nothing knows | `It stopped. What it said:` and the last six lines of its screen | `src/bombadil/remote.py` (`start`, `State.tail`) |
| `tmux` will not start the session | `Could not start it: <tmux's message>` | `src/bombadil/remote.py` (`start`) |
| No user session to make a scope in (a text console or an SSH shell without one) | `Remote control can only be started from your desktop, so that Bombadil can tell its sessions from you. Say “remote” in the pill.` | `src/bombadil/remote.py` (`NO_SCOPE`) |
| The folder given is not a folder | `<folder> is not a folder.` | `src/bombadil/remote.py` (`start`) |
| It is slow to connect | After 25 s the starting line above, which is not a failure; `bombadil remote url` gives the link once it is up | `src/bombadil/remote.py` (`start`, `STARTING`, `url`) |
| It lost its connection and is trying again | `Remote control lost its connection and is trying again. Check the Wi-Fi if it does not come back. `bombadil remote show` shows it.` The link from before is not offered until it is back | `src/bombadil/remote.py` (`RECONNECTING`, `LOST`) |
| A sentence about a remote anything | `why is my remote desktop slow` is not a word: it goes to the agent | `src/bombadil/launcher.py` (`match`) |
| A remote prompt on a computer with no restore points | It runs, and no restore point exists to undo it. The remote session has permission questions off | `bin/bombadil` (`snapshot`), `src/bombadil/remote.py` (`FOLDER_SETTINGS`) |

## 26. The day, and joining a call

**The person wants** to see what is on today before they let go of `Enter`, with no model and no waiting for a network, to be told before the next meeting begins, and to be in its call with one press here and one on the call's own page.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant C as connection service
    participant K as the day's card
    participant B as browser service
    U->>P: today
    P->>A: prompt, a launcher word
    A->>C: events, with fresh
    C-->>A: the copy it keeps, at once
    A-->>K: card list:today
    A-->>P: Design review at 10:00, then 2 more.
    C-->>A: push calendar, when the new look found a change
    A-->>K: the card, drawn again
    U->>K: press Join
    K->>A: card_action join, with the event
    A->>A: open the call in a window of its own
    A->>B: point at the call's own button
    U->>B: press Join now, on the call's page
    Note over A: later, five minutes before a meeting
    A->>C: events, asked again
    A-->>P: notice, Design review in 5 min · Meet, with Join and Brief me
```

How the copy is made and what an event holds are in [the calendar contract](../CALENDAR.md), and the path through agentd is in [the day](../architecture/agentd.md#the-day). This flow is built (#72) and was run only against calendar files written for the tests and pages that imitate a call's. No real Google, Microsoft, Canvas, Moodle or iCloud account and no real call on Meet, Teams, Zoom, Webex or Jitsi has been tried.

1. `today`, `my day`, `my calendar`, `what's on today`, `what do I have today` and `calendar` are launcher words, alone or after `show` or `open` ([the launcher words](keys-and-timings.md#the-launcher-words)). The line reads `Looking at your day`. agentd asks the connection service for the events it keeps a copy of, which needs no network, and the service looks at the calendars again behind the answer, unless it tried less than two minutes ago.
2. The card comes above the pill, titled `Today · Fri 25 Dec`, with one line under the title that says how fresh it is: `From your calendar · as of 08:51`, or `From 2 calendars · as of 08:51`. The rows are in the order of the day, whole-day events first, each with its time in a column of its own, its title and a second line with what helps in a glance: the room, the call and the people by the names they go by (`Meet · Priya, Leo and 2 more`). The last line says how the next day that has a meeting starts: `Tomorrow starts at 09:30 with Roadmap review`, or `Monday starts at 09:30 with …` over a weekend. It leaves that out when a day between was not read, because passing a day over would say that it is empty.
3. Every state is a shape and words, and never only a colour. What is due has a red bar and says so, and it stays red as `was due` for the rest of the day, because a calendar does not say whether a thing was handed in. What is due at midnight is on the day that ends then, with `24:00` in the column. Two meetings that overlap have a triangle and name each other: `Clash: Café shift until 20:00`. What is on now has a bright bar, a bright time and `now, until 10:50`. What is over is dim. A free stretch of an hour or more that is still ahead is a quiet row, `Free until 15:30`. It is drawn only when the whole day is known: every calendar was read, none hides its link, and the copies reach as far as that day.
4. The line above the pill says what is on or next: `Design review at 10:00, then 2 more.`, `Nothing left today.` or `Nothing on your calendar today.` On an empty day the card is one quiet row that says the same. A day is called empty only as far as it was read: when a calendar could not be, or its copy does not go as far as that day, the line and the row say `Nothing on the calendars I could read.`, and a calendar that hides its link is named, `Nothing on your calendar today. Office opens its own page.`
5. A click on a row, or `Enter` or `Space` on it, opens the event's own page in the browser panel ([flow 9](#9-the-browser-panel-and-a-link-from-the-terminal)). Answering an invitation, moving a meeting and making one happen there, by the person's own press: Bombadil only reads.
6. `Join` stands on every row whose event has a call that Bombadil knows and that is not over. At most one is orange: the call that is on, or the next one, which takes the orange five minutes before it begins. From the keyboard, `Super` opens the pill and `Tab` in its empty field goes to the orange `Join`, or with none to the first row that opens something and is not over; `Enter` presses it and the keyboard goes to the window that opens, and `Shift+Tab` goes back to the pill. The press puts away the panel or drawer that shows, says `Opening Meet. Joining is yours.` and opens the call's page in a window of its own, floating in the middle of the desktop, with the panel's own browser and so with its sign-ins. A call that is open already is brought back and not opened twice. The browser service then looks for the call's own button, for up to 25 s on each page the call goes on to and three minutes in all, and draws an orange ring with `Yours: Join now` around it for a minute. It looks only on the service's own pages. It never presses the button, and never the camera or the microphone.
7. A card that is left open stays true. It is drawn again when a meeting begins or ends, five minutes before a call, and when the service says that a calendar changed or can or cannot be read from now on. At midnight the card of today becomes the card of the next day, and a card of another day stays that day. While it is open the clock is looked at once a minute, and when the machine slept for longer than that, or its clock was set, the card is drawn again within seconds. A card that is drawn again keeps the keyboard, and the place the person scrolled to. A card the person has put away does not come back for any of this. Nothing runs for it while no day's card is open.
8. At the boot greeting the day's first meeting, what is due within 48 hours and the agent's drafts that wait for a press can be the fact in the line ([flow 19](#19-the-name-card-and-the-greeting)).
9. Before a meeting one line rises above the pill, with no model and nothing open: `Design review in 5 min · Meet`. `Join` is on it when the meeting has a call, and `Brief me` when it has a call or somebody to meet. It comes five minutes before the start, or as long before as the calendar's own reminder says when that is between 1 and 60 minutes, for each event at a time that takes the person's time and has a call, guests or a reminder. The copy is asked again when the time comes, so a meeting that was moved, declined, called off or is over gets no line, and one that is owed already because the meeting was only just made comes within seconds. Meetings that begin together each get a line, four at most, and one with a call stands in front. While four lines are up, a meeting that begins later than all of them waits: its line comes within seconds when one of them goes (`Join`, the `×`, or its time is over), and at the latest when it begins itself. A line that a newer one, such as a new mail, pushed off left no place, and an error that is up takes one of the four.
10. The line counts its minutes down (`in 4 min`, `is starting`, `started 2 min ago`) and stays where it is while it does. It goes before ordinary news and over the setup line. A warning goes before it until it has had the line for 12 s, and is back when the meeting's line is gone. `Tab` in the empty pill goes to its buttons, when no list card is up ([the keys](keys-and-timings.md#in-the-pill)). The line goes when `Join`, on the line or for the same meeting on the card, has opened the call, with its `×`, ten minutes into the meeting or at its end when that is sooner, or when the meeting is moved, declined or called off. `Join` does what `Join` on the card does, and a `Join` on the card before the line has come means that it does not come any more. `Brief me` starts a turn that asks `Brief me for my 10:00 meeting: what it is about, who is in it, and what I should have ready.`; it names the meeting by its time only, because a title is somebody else's words, and which meeting it is goes along as a note to that one turn. A second press within a minute starts nothing more. The line stays, for `Join`. In the Autopilot list ([flow 28](#28-tell-me-when-it-is-done)) these lines are one row, `Meeting lines`, with the time of the next one and `Pause` or `Resume`. It has no `Stop`, and it is not there while no meeting is ahead, unless it is paused.
11. The agent has the same day through a tool that only reads, `calendar`: a day, a span of days up to 45 ahead, or one event with its notes ([os-mcp](../architecture/os-mcp.md#the-tool-catalogue)). For one day it also puts that day's card on the screen. What it returns is other people's words between marks, the step reads `Looking at your calendar`, and a draft made after it carries the warning of [flow 20](#20-a-message-a-reply-and-the-press). For each day it says what is not known, so that a day whose calendar could not be read, or that is past what the copy holds, is not called free.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| No calendar is connected | The question, at once: `Which calendar shall I connect?`, with `Google`, `Outlook` and `Another` ([flow 27](#27-connecting-a-calendar)). An older card goes, so that the question is seen. While the AI rests the line that says so waits until the question has gone, and after a press on it until the pill comes up again or another line goes. While a turn runs the question shows over the turn's line for 8 s without its buttons, and it stands there with them when the turn ends | `src/bombadil/agenda.py` (`show`, `choose`, `asks`), `shell/PillState.qml` (`handle`) |
| The only calendar is still being set up | In red, and nothing is asked again: `Setting up your calendar is already under way.`, `Looking at that calendar.`, or for one whose link is stored and that could not be reached, why | `src/bombadil/agenda.py` (`show`, `_under_way`) |
| The only calendar hides its private link | Its own page for today slides in, in the browser panel, and the line reads `Opening your calendar's own page. It keeps no copy here, because its private link is hidden.` No card | `src/bombadil/agenda.py` (`show`, `OWN_PAGE`) |
| One of several calendars hides its private link, or each does | The card is drawn, with a row at its end for each hidden one: its name and `Hides its link. Open its page.` A click opens that calendar's page | `src/bombadil/today.py` (`_about`) |
| The connection service is not running, or does not answer in 3 s | In red: `Connections are not running yet.` or `Connections did not answer in time. Try again in a moment.` No card | `src/bombadil/agenda.py` (`show`), `src/bombadil/connect/watch.py` (`said`) |
| The machine is offline | The card, from the copy, with the time of the last look that worked. The service tries again after a minute, then less often | `src/bombadil/connect/caldriver.py` (`WAITS`) |
| One of several calendars could not be renewed | The card, with that calendar named under the title: `Office not read since Tue 18:00`, or `Office could not be read` when there was never a copy. When it is in error a row at the end has its name and the reason, `The private link of this calendar no longer works. Connect it again.` The only calendar says its reason under the title | `src/bombadil/today.py` (`_say`, `_missed`, `_about`) |
| More than twelve things in a day | The free stretches go first, then what is over, the oldest first, then the whole-day events after the third, then the end of the day, and what is due last of all. The line under the rows begins with `and 3 more today` | `src/bombadil/today.py` (`_fit`, `_foot`) |
| The same meeting is in two calendars | One row, the one that says more ([D-1844](../decisions/everyday-work.md#d-1844)) | `src/bombadil/today.py` (`_folded`) |
| The calendar's link gives busy times only | Rows titled `Busy`, with their times. `Connected here` says why | `src/bombadil/connect/caldriver.py` (`BUSY_ONLY`) |
| The meeting was moved or taken away before `Join` is pressed | `I could not find that meeting any more.`, or `That meeting has no call I know.` when its call is gone | `src/bombadil/agenda.py` (`join`) |
| The call's address is on no service Bombadil knows | No `Join` on the row. A click on the row opens the event's page, where the link is | `src/bombadil/calls.py` (`call_of`) |
| The call would not open | In red: `Meet would not open: chromium is not installed. A press on the meeting opens its page, which has the link.` The address is in no line and no log. A line before the meeting stays, for another press | `src/bombadil/agenda.py` (`join`), `src/bombadil/calls.py` (`open_call`) |
| The call's page is in a language other than English, or its button has other words | The page opens and nothing is pointed at. The button is there to be pressed | `src/bombadil/calls.py` (`_BUTTONS`, `point_at_join`) |
| `Join` pressed twice | One window: a second press within 3 s opens nothing, and a later one brings the window back. Two Webex meetings cannot be told apart by their windows, so for Webex only the call that was opened last is brought back, and any other one opens again | `src/bombadil/calls.py` (`open_call`, `_window_of`) |
| `today` or `Join` from a process inside an agent's turn | `today` draws the card, since reading is allowed. `Join` does nothing | `src/bombadil/agentd.py` (`_card_action`) |
| The meeting is moved, declined or called off while its line is up | The line goes, and a meeting that was moved gets one at its new time. A declined one is known only in a calendar from a Google link | `src/bombadil/agenda.py` (`plan`) |
| The lid was closed, or agentd or the connection service was away, when a line was due | The line comes a few seconds after they are back. Once the meeting has run for five minutes none comes | `src/bombadil/agenda.py` (`plan`, `joined`, `meeting`), `src/bombadil/today.py` (`meeting_due`) |
| The connection service runs but does not answer when a line is due or the times are worked out, or systemd does not take the times | It is tried again every 15 s, four times, and the line comes with the first try that works | `src/bombadil/agenda.py` (`meeting`, `plan`, `_ask_again`) |
| The connection service does not answer when `Join` on the line is pressed | In red: `Connections did not answer in time. Try again in a moment.` The line stays, for another press | `src/bombadil/agenda.py` (`join`) |
| The lid was closed while a line was up | Within seconds of waking it says the right minutes, or is gone when its time is over | `src/bombadil/agentd.py` (`_clock_moved`), `src/bombadil/agenda.py` (`_count_down`) |
| The machine's clock was wrong and is set | The times are worked out anew within seconds. A line that was said too early goes and comes again at its time | `src/bombadil/agentd.py` (`_clock_moved`), `src/bombadil/agenda.py` (`plan`) |
| agentd is started again while a line is up | The line goes with it and is said once more, unless the meeting has run for five minutes | `src/bombadil/agenda.py` (`joined`, `plan`) |
| A turn is running when a line comes | Its words show for 8 s over the turn's line, without `Join` and `Brief me`. The line with its buttons is there when the turn ends, and `today` has `Join` meanwhile | `shell/PillState.qml` (`_notice`) |
| `Meeting lines` is paused in the Autopilot list | No line until `Resume`, also after a restart and when a calendar changes | `src/bombadil/standing.py` (`schedule`) |
| `Brief me` while the AI rests or is signed out | The question waits in the queue ([flow 14](#14-the-ai-resting)); signed out, the sign-in starts | `src/bombadil/agentd.py` (`_ask_as`) |

Not built: reading a hidden calendar live into the card ([D-1842](../decisions/everyday-work.md#d-1842)), a far guest's own time beside a meeting's, and the titles giving way to a count while the screen is shared ([not built yet](../CALENDAR.md#not-built-yet)).

Tests: `tests/test_today.py` (the card, its rows, the line, the foot, the times it changes and which meetings get a line, with a time and a zone given), `tests/test_agenda.py` (the word, `Join`, the redraw, a card left open and the line before a meeting, against a stand-in for the service), `tests/test_calls.py` (which links are calls, the window, and the pointer against imitation pages, once in a real headless Chromium where one starts), `tests/test_today_qml.py` (the card's face, offscreen), `tests/test_agentd_connect.py` (the word, `Join` and the line before a meeting as Autopilot's watcher, through a real agentd), `tests/test_pill_qml.py` (a line that counts down during a turn), `tests/test_connect_tools.py` (the agent's tool), `tests/test_hypr.py` (the call's window rule) and `tests/test_connect_e2e.py` (from the pasted link to the day and the call, with the real service).

## 27. Connecting a calendar

**The person wants** their meetings on this computer without making an app, giving a password or signing in to anything new, and wants the key to their calendar to stay away from the AI.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant W as calendar's settings page
    participant B as browser service
    participant C as connection service
    U->>P: connect calendar
    A-->>P: Which calendar shall I connect?, with Google, Outlook, Another
    U->>P: Google
    A->>C: add_connection, calendar
    A->>B: open the settings page
    A-->>P: notice, what to press next, with Cancel
    U->>W: choose the calendar, press Integrate calendar
    B->>C: the private link, read off the page and stored
    C->>C: fetch the calendar and keep a copy
    A-->>P: notice, Your calendar Work is connected.
```

A calendar has a private link: whoever holds it can read the calendar, so it is kept as a key is, in the connection service's store ([the connection](../CALENDAR.md#the-connection), [D-1840](../decisions/everyday-work.md#d-1840)). It is in no line, card, log or prompt. This flow is built (#72) and was tried on no real account: the words on Google's and Outlook's pages are from memory, and the walk was run only against pages that imitate them.

1. `connect calendar` asks `Which calendar shall I connect?` in a notice with `Google`, `Outlook` and `Another`, which stays for ten minutes. `Connect` on the row `Calendar` of `Connected here`, and `today` with no calendar, ask the same. The question is on the line at once, with a card open and while the AI rests too, and after the press the first step of the setup is. `connect google calendar` and `connect outlook` skip the question. Each is the person's own act, as in [flow 21](#21-connecting-a-service): from inside an agent's turn it is refused.
2. **Google.** The line reads `Setting up your calendar. I will say each step.`, Google Calendar's settings open in the browser panel, and one notice with `Cancel` says each step in place of the last: `Google Calendar's settings are opening. Sign in if Google asks. Then, under Settings for my calendars, choose the calendar to connect.`, then `Now press Integrate calendar. The secret address is there.` On the page an orange ring marks what to press (`Yours: choose the calendar`, `Yours: Integrate calendar`). When the page shows the address as dots the notice says `The secret address is covered. Press the eye beside Secret address in iCal format to show it.`, with `Yours: Show` on the eye. The browser service reads the address off the page and hands it straight to the connection service. The notice then reads `I have the private link. Looking at that calendar.` until the first look is over. A sign-in that comes first is the person's, and nothing is pointed at there.
3. **Outlook.** The page of shared calendars opens, on the host of an Outlook that is open in the panel already, else on the address for work accounts. Publishing is a change to the person's account, so the notice says that before anything is pressed: `Publish makes a private link in your Outlook account, which changes it. Under Publish a calendar, choose yours and Can view all details, then press Publish.` The ring is on `Publish`. A calendar that was published before is taken as it is.
4. **Another**, for iCloud, Canvas, Moodle and anything else that gives a calendar's private link. The notice reads `Copy the calendar's private link, then press Use it. I keep it away from the AI.`, with `Use it` and `Cancel` and no time. `Use it` looks at what was copied; when that is a calendar's address the notice reads `Looking at that calendar.`
5. **A link typed or pasted into the pill** is taken as the same thing, with words around it or not. It is taken out before the words are matched, logged, queued or sent to another client ([D-1843](../decisions/everyday-work.md#d-1843)). The line reads `That is a calendar's private link. I kept it from the AI.` and the notice goes on as in step 4.
6. The end. After a walk: `Your calendar “Work” is connected.` for 30 s. After a link: `“Work” is connected. Say today.` A calendar that gives busy times only is connected and says so: `This link gives busy times only, so events have no names.` A link that is stored while the calendar cannot be read yet is kept, after a walk too: the notice says why and stays, and becomes `“Work” is connected. Say today.` once the calendar was read, also when the connection service was away meanwhile. There is one such line for each calendar, however often its link was given. From then on the service looks at it every 15 minutes.
7. A second calendar is connected the same way, and the day shows them together. A link that is connected already is not taken twice, in whichever spelling it comes. A calendar that stopped working and is connected again takes the place of the dead one, copy and all, when the service knows it for the same calendar (by Google's calendar id, by Moodle's user and what the link was made for, or by Outlook's mailbox or account and the calendar's name). After a link the notice then reads `“Work” is connected again. Say today.` An old one that is found dead only after its new link was given goes then.
8. `Disconnect` in `Connected here` deletes the link and the copy: `Disconnected Calendar: Work. I no longer read it.` The link itself still works for whoever has it. The person takes that back in the calendar's own settings (Google's `Reset`, Outlook's `Unpublish`).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The account hides the private link (a work or a school account, often) | On Google the notice first says, after 2 s, `This calendar shows no private link. Choose another one, or wait and I will keep its own page.`, because somebody else's calendar looks the same. The walk ends when no other one was chosen for 20 s: `This calendar hides its private link, so “today” leads to Google Calendar's own page. Say connect calendar to choose another one.` On Outlook it ends after 4 s, or 20 s on a page that offers no sharing either: `This calendar hides its private link, so “today” leads to Outlook's own page.` The calendar is kept as its page, with no copy and no warning | `src/bombadil/connect/calendar_setup.py` (`_Google.step`, `_Outlook.step`), `src/bombadil/connect/caldriver.py` (`_hide`), `src/bombadil/connect/watch.py` (`connection`) |
| A second calendar of the same service hides its link too | The walk ends with `This calendar hides its private link. Google Calendar's own page is connected already, so there is nothing to add.` (or Outlook's), and no connection is kept for it | `src/bombadil/connect/calendar_setup.py` (`go`), `src/bombadil/connect/watch.py` (`_finished`) |
| The calendar the person chose is connected already | The walk stays on the page: `That calendar is already connected. Choose another one under Settings for my calendars.`, or on Outlook's `The calendar published there is already connected. Choose another one and press Publish.` After `Another`, `That calendar is already connected.`, an ordinary line for 30 s | `src/bombadil/connect/calendar_setup.py` (`_take_link`), `src/bombadil/connect/service.py` |
| The link belongs to a calendar that is here and stopped working | The service looks at that calendar at once: `That calendar is here already. I'll look at it again.` After a link that was typed or copied, the notice then says how that went: that the calendar is connected, or what is wrong with it. The walk on Google's page ends with the sentence. The one on Outlook's page, which lists the links of several calendars, goes on to the next | `src/bombadil/connect/service.py`, `src/bombadil/connect/calendar_setup.py` (`_take_link`), `src/bombadil/agenda.py` (`take_link`) |
| The connection service goes away before the link was stored | In red, once it is back: `The private link was not stored. Say connect calendar to try again.` When the link was stored after all, the calendar is waited for as in step 6 | `src/bombadil/agenda.py` (`_walked`, `NOT_STORED`) |
| The buttons have other words, or another language | Nothing is ringed, and after 8 s the notice says what it looks for: `Look for Integrate calendar on the page.` The address itself is found by its shape, whatever the page's language | `src/bombadil/connect/calendar_setup.py` (`_help`, `_Google.link`) |
| The link never comes | After 13 minutes, in red: `I did not see the calendar's private link, so I stopped. Say connect calendar to try again.` agentd ends any setup after 15 | `src/bombadil/connect/calendar_setup.py` (`_found`, `LINK_WAIT_S`), `src/bombadil/connect/watch.py` (`SETUP_SECONDS`) |
| `Cancel` on the notice, or `stop` or `cancel` typed | `Setup stopped.` for 20 s. The pointer goes and a connection that was half made is taken away. When the connection service does not answer just then, that is tried again every 5 s, up to 12 times. The browser panel stays as it is | `src/bombadil/connect/watch.py` (`stop_setup`, `_finished`, `_drop`) |
| `connect calendar`, `connect outlook` or `Connect` while a walk runs, or `today` with no other calendar | `Setting up your calendar is already under way.` One walk at a time | `src/bombadil/agenda.py` (`connect`, `_under_way`) |
| The tab is closed, or the browser service is not running | The walk ends in red with its own sentence | `src/bombadil/connect/calendar_setup.py` (`run_setup`) |
| What was copied is no calendar's link (a calendar's web page, a sentence, nothing) | The notice stays, with both chips: `What you copied is not a calendar's private link. Copy that link, then press Use it.` | `src/bombadil/agenda.py` (`_from_clipboard`), `src/bombadil/connect/calendar_setup.py` (`clean_link`) |
| The link leads to something else, or no longer works | `That link does not lead to a calendar.` or `The private link of this calendar no longer works. Connect it again.` A link that was just copied leaves no connection behind. Only the last try that failed has its red line, and the next try puts it away. A calendar that worked before keeps its row, its copy and this sentence, and is looked at again every 15 minutes | `src/bombadil/connect/caldriver.py` (`FAULTS`), `src/bombadil/agenda.py` (`_became`, `_forget`) |
| The calendar cannot be reached yet | `I can't reach that calendar yet. I'll keep trying.` The link is kept, the service goes on, and the line stays until it can say that the calendar is connected | `src/bombadil/connect/caldriver.py` (`UNREACHED`), `src/bombadil/agenda.py` (`_became`, `_reached`) |
| The calendar's file is over 20 MB, or too much for the reader's own limits | `That calendar is too big to keep a copy of.` The other calendars and Slack go on: the file is read in a process of its own | `src/bombadil/connect/caldriver.py` (`FAULTS`), `src/bombadil/connect/ics.py` |
| A private link is written to agentd from inside an agent's turn | `Connecting a calendar is yours to do. It cannot be done from an agent's turn.` | `src/bombadil/agentd.py` (`_calendar_link`) |
| A private link is in what an app or a coding session asks, or in what was selected on the screen | Nothing is asked and nothing is connected: `There is a calendar's private link in that, so I kept it from the AI. Paste it into the pill yourself to connect it.` | `src/bombadil/agentd.py` (`_calendar_link`) |
| A link whose shape is not known as a calendar's is typed into the pill | It is taken for an ordinary address and goes to the agent as a prompt. `Another` is the way for such a link when it is a calendar file at all | `src/bombadil/connect/calendar_setup.py` (`private_link`) |
| The address of a public calendar file that has a UUID or a long random name in it is typed into the pill | It is taken for a private link: kept from the agent and connected | `src/bombadil/connect/calendar_setup.py` (`private_link`) |

Tests: `tests/test_calendar_setup.py` (both walks against imitation pages, in a real headless Chromium where one starts; the shapes of the links, and what was copied), `tests/test_agenda.py` (the question, `Another`, a link that leads nowhere, a duplicate and one that cannot be reached), `tests/test_connect_calendar.py` (the looks, the states and their words, `Disconnect`, and that a link is in nothing that is said or logged), `tests/test_ics.py` (the reader), `tests/test_agentd_connect.py` (a typed link through a real agentd) and `tests/test_connect_e2e.py`.

## 28. Tell me when it is done

**The person wants** to say what they are waiting for, stop thinking about it, and be told once it is so, or each time it happens.

```mermaid
sequenceDiagram
    actor U as the person
    participant P as the pill
    participant A as agentd
    participant S as systemd, the user's own
    U->>P: tell me when a PDF lands in Downloads
    P->>A: a turn
    A->>A: set_watcher: try the check once
    A->>S: a unit file, enabled
    A-->>P: I am watching Downloads for you.
    Note over S: a day later, no AI and no turn
    S->>S: a look: is it so?
    S->>A: standing-fire
    A-->>P: invoice.pdf is in Downloads, with Open and Stop watching
    U->>P: autopilot
    A-->>P: the list, with Pause and Stop on each row
```

1. The person says it in their own words: `tell me when the ISO in Downloads is complete`, `remind me at five to call the dentist`, `let me know whenever a PDF lands in Downloads`. The line reads `Making a note to tell you: <title>` for one time or `Keeping an eye on <title>` for every time. When it also starts a command, the line says so and shows the command with the mark it would have if it ran now.
2. The turn ends at once with one sentence, such as `I will tell you when it is there.` Nothing waits in it. When it is so already, the agent says that and keeps nothing.
3. When it comes true, one line rises above the pill with the sentence that was asked for. About a new file it has `Open`; a watcher's has `Stop watching`. It stays until the person presses something on it or its `×`, over a restart too. It does not wait for a sign-in or for the line under an open card, and during a turn it shows for 8 seconds over the turn's line and again when the turn ends.
4. A watcher that speaks again keeps to its one line: `c.pdf is in Downloads · 3 times since 12:10`, and `Open` is the folder.
5. A time that went by while the computer was off is told at the next sign-in: `Late, this was for 17:00: Call the dentist`. A line that nobody put away says what day it is from when it is said again: `From Tue 17:00: Call the dentist`.
6. `autopilot`, `what are you watching`, `promises` or `my reminders` opens the one list of everything that runs on its own: Routines, Promises, Watching, Running now, The machine's care, Something else. Each row says how it looks, whether it runs a command, and when it last spoke or comes next, with `Pause` or `Resume` and `Stop`. The lines before meetings are a row there too, with no `Stop` ([flow 26](#26-the-day-and-joining-a-call)). A click on a row opens the drawer with the person's words, the check and what it last found, and the list stays beside it. `Tab` in the empty pill goes to the rows, and `Shift+Tab` back.
7. `pause new pdfs`, `resume new pdfs`, `stop watching new pdfs` and `forget the dentist` do the same by name, with no model.
8. Something to do again and again is a routine: `every night, clear old installers out of Downloads`. It is done once at once, and the closing line says `I'll do this every night at 22:00.` What a turn kept, of any kind, stands beside its closing line as a small chip with a clock, its title, when, and `Stop`, and slides into the dot after 10 seconds.
9. The next runs wait until nobody has touched the computer for 5 minutes, unless the person named the hour. Each is a turn with a restore point. It does not click or type in the browser, because nobody watches: its closing line says what needs that. Back at the computer, While you were away says what ran and how it ended, with `Undo` when it changed the system.
10. `run clear old installers` runs it now, once, even when it is paused. `hold everything` keeps routines and the machine's own care waiting until `resume everything`, over a restart too; promises and watchers still speak.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The check does not work when it is made | Nothing is kept. The agent is told why and mends it in the same turn | `src/bombadil/standing.py` (`_first`) |
| The person presses Stop while it is being set up | `Stopped.`, and nothing is kept | `src/bombadil/standing.py` (`add`, `still`) |
| The check stops working later | After a day and five looks, or at the second look when a command in it is gone: `I cannot check “<title>”: <what it said>` in red, with `Fix` (a turn that mends it) and `Stop`. Until then the row says `has not managed to look since <time>` | `bin/bombadil-check`, `src/bombadil/autopilot.py` (`_broken`) |
| A download is slow, or stalls | Nothing until the file is whole: for up to a minute after the last bytes, while the program that writes it has it open | `bin/bombadil-check`, `src/bombadil/standing.py` (`_WRITTEN`) |
| A disk or a share is unmounted and comes back | Nothing for what it held already; what was added meanwhile is told | `src/bombadil/standing.py` (`_LAND`) |
| The laptop is offline or shut | Nothing. It looks again when it can | `bin/bombadil-check` |
| agentd is not running when it comes true | The line comes when agentd is back | `src/bombadil/autopilot.py` (`start`) |
| More lines than there is room for | Four are up. The rest come back, the newest first, as those are put away | `src/bombadil/notices.py`, `src/bombadil/autopilot.py` (`_fill`) |
| `stop <name>` could mean two things | It goes to the agent, which asks: two rows with that title, an app or a project of that name, or a question (`cancel the dentist?`) | `src/bombadil/launcher.py` (`_kept_action`) |
| A routine fails | Its row says `did not work 22:04` and its last line. After the second in a row it is paused and one red line says so, with `Fix` (a turn that puts a mended one in its place, or resumes it) and `Stop`. The line is there after a restart too | `src/bombadil/standing.py` (`ended`), `src/bombadil/autopilot.py` (`_mend`) |
| A routine comes due with no network, or with the plan used up | Nothing. It runs once when it can, and that is no failure. A routine that needs no AI goes ahead of it | `src/bombadil/agentd.py` (`_routine_start`) |
| The plan runs out in the middle of a routine | It is due again and runs once the limit has lifted, unless it was stopped, paused or held meanwhile | `src/bombadil/agentd.py` (`_routine_again`), `src/bombadil/standing.py` (`again`, `begin`) |
| `resume everything`, and a timer of the machine will not start | `Routines run again. Could not start “<name>” again: <why>. It starts by itself when the computer does.` | `src/bombadil/upkeep.py` (`release`) |
| `Undo` in While you were away, and something else ran after it | Nothing is undone, and the line says so. After `Undo` in the pill the card's own is gone | `src/bombadil/agentd.py` (`_away_undo`), `src/bombadil/away.py` (`undoes`) |
| The agent says "I'll let you know" and sets up nothing | It is asked once, before the turn ends, to keep the promise or to take it back; the person sees the second answer | `bin/bombadil-promise-check` |

Tests: `tests/test_routines.py`, `tests/test_routine_turns.py` and `tests/test_promise_check.py` (routines, holding, the machine's care, the promise check), `tests/test_standing.py` and `tests/test_autopilot.py` (the units, the looks, the lines, the list and the words, with a stand-in for systemd), `tests/test_pill_qml.py` and `tests/test_connect_cards_qml.py` (the line and the list in the bar), and `tests/standing/on_systemd.py` on a real systemd. How it is built is in [Autopilot](../architecture/autopilot.md).

## 29. From a repeat to a word

**The person wants** nothing in particular: they keep asking for the same thing, and it should get shorter without anyone asking them to set it up.

Counting runs in agentd, reads what the ledger already keeps and calls no model. What it counts, the thresholds and every op are in [the contract](../LOOP.md) and [the loop](../architecture/loop.md).

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant L as the loop's service
    participant C as the chip and card
    U->>P: show me my passwords (the third time, on a second day)
    P->>A: prompt
    A->>A: the turn runs as any other
    A->>L: the finished row
    L->>L: count, group, choose one offer
    L-->>C: noticed, 1 row
    U->>C: pointer on the chip, then Make the word
    C->>A: noticed_do accept
    A->>L: only for the person's own press
    L->>L: write words.toml
    L-->>P: Made “my passwords” open Passwords. Undo
    U->>P: my passwords
    P->>A: the word opens the app, no model
```

1. The person asks for the same thing for the third time, on at least two days within 21, and it was worth something: the turns together took 45 s, or each ran three steps, or what was typed was a near miss of a word that exists. Nothing happens on the line and nothing moves: the turn ends as any other.
2. A few seconds later, with no turn running and the keyboard not in the pill, `noticed 1` stands beside the pill. It has no dot, no colour and no sound. At most one new offer comes a day, and three a week.
3. The pointer rests on the chip and the card peeks: the person's own words, `4 times on 3 days`, one line of what would happen, and one button. `Other ways` shows the other form when there is one.
4. `Make the word` is the ask. The line says what was made, with Undo, the chip goes, and typing the word opens the app or panel from then on with no model, in a session with no plan left too.
5. An offer of an app (`Make an app`) sends an ordinary turn to the agent instead, with its restore point and its own steps on the line. While the AI rests, the ask waits in the queue with the person's other asks.
6. `Not now` puts the row away until its count has doubled or 30 days have passed, `Never` for good, and an offer left alone for 14 days counts as `Not now`. Two left alone in a row, or two `Never`, rest every offer for 30 days.
7. The words made are in the Noticed window (`noticed`), each with its Undo. One not used for 28 days is put away, with a way to bring it back.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| An agent, a script or a coding session tries to press the button | Nothing changes, and the caller is told `That is yours to press. It cannot be done from an agent's turn.` | `src/bombadil/loop/service.py` (`_theirs`) |
| A process of an agent's turn says `hide noticed` | `Hiding Noticed is yours to do. It cannot be done from an agent's turn.`, and the chip stays | `src/bombadil/agentd.py` (`handle`) |
| The login is gone when the turn that makes the app starts | The sign-in opens, the ask runs again after it, and the app gets its line and its Undo as if nothing had happened | `src/bombadil/agentd.py` (`_signed_out_turn`), `src/bombadil/loop/service.py` (`_app_row`) |
| The loop's notes cannot be read or written | `Noticed cannot look at its notes right now, so nothing was changed.`, for `Forget what I ask` and `Clear what it found` too | `src/bombadil/loop/service.py` (`NOT_SAVED`) |
| The word is already the name of an app, a panel or a launcher word | It is not offered; and were an app of that name made later, the app wins | `src/bombadil/loop/words.py`, `src/bombadil/launcher.py` (`match`) |
| The person does not want any of this | `hide noticed` puts the chip away and holds every offer, and it stays that way over a restart. Counting goes on, on this machine only; `bombadil loop forget` makes it forget what was asked | `src/bombadil/loop/`, `bin/bombadil` |
| A full-screen window covers the desk's screen | No chip and no card there; a card that was up goes and gives the keyboard back, and `noticed` opens the Noticed window. A tap on Super opens no field, holds the keyboard until a second tap or for 20 s, and is told to agentd as called off, not as a tap that failed | `shell/shell.qml` (`onCapsuleChanged`, `noticedOpened`, `onSummonedChanged`) |
| agentd is away | The chip goes with the socket and comes back with it | `shell/LoopState.qml` |

## 30. Locking the screen and coming back

**The person wants** to walk away without anybody reading their screen, and to be back at their work with one password.

A lock needs a password. A computer installed with a disk password has one from the start, because the installer sets the same word for both. The live stick, and a computer installed without a password, have none, and there nothing locks, by hand or by itself: a lock that nobody can open is worse than an open desk.

```mermaid
flowchart TD
    A["Super+L, the word lock, the lid, ten minutes alone, any sleep"] --> B{"bombadil-lock: does the account have a password?"}
    B -->|"no, or it cannot be told"| C["nothing locks"]
    C --> D["after a key or a word, the line says why"]
    B -->|yes| E["bombadil-lock.service: hyprlock takes the screen"]
    E --> F["the lock screen: the mark, the clock, the field"]
    F -->|"a wrong password"| G["amber: That is not the password. Try again. Keyboard: English (US)"]
    G --> F
    F -->|"the password"| H["the desk, as it was"]
    E -->|"hyprlock crashes"| I["the screen stays locked, systemd starts it again"]
    I --> F
```

1. The first time, the person types `set a password` (also `change my password`). The details drawer opens with `passwd` in it and says what the password is for: `This is the password of your account. It opens the lock screen.` It asks for the old password when there is one, takes three tries, and ends with `Your password is set. The word lock locks the screen.` The line reads `Opened the password.` The password goes into the program that sets it, never into the pill, so neither the agent nor a log sees it.
2. The person presses `Super+L`, or types `lock`. The word answers `Locking the screen`, then `Locked.`
3. The screen goes to the dark ground with the mark, the clock and one field in the pill's shape at the pill's place: `Type your password.` Nothing of the desk is behind it. A turn, a job and the coding sessions go on working under it.
4. After a minute the screen goes off. A key or the pointer brings it back.
5. The person types the password and presses Enter, and the desk is there as it was. The keys for the sound, the light of the screen and the music work on the lock screen too. `Print`, `Super+L` and the pill do not.
6. When the person forgets to lock, the computer does it: the light goes down after 5 minutes, and comes back exactly as it was at the first touch; the screen locks after 10; it goes off half a minute later; and on battery the computer sleeps after 20, when nothing works or plays. A video that plays holds all of that off. [Every time](keys-and-timings.md#lock-idle-and-sleep) is in one table.

[The lock](../architecture/hardware.md#the-lock) says how it is built, and [the security model](../security-model.md#the-lock-screen) what it does and does not protect.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| There is no password yet | `Set a password first: type "set a password".`, on the line for 3.5 s after the key and as the answer to the word. When it was the ten minutes, nothing is said and the screen goes off unlocked | `bombadil-lock` (`password`), `shell/LevelState.qml` |
| It cannot be told whether there is one | `The screen is not locked: it could not be told whether you have a password.`; after the key, `The screen could not be locked` | `bombadil-lock` (`lock`) |
| `hyprlock` does not start | `The lock screen did not start, so the screen is not locked.` | `bombadil-lock` (`lock`) |
| A wrong password | About two seconds, then `That is not the password. Try again.` in amber for five, and after it the layout the lock reads the keys with, such as `Keyboard: English (US)`. No number of tries shuts the account out | `packaging/bombadil/root/etc/pam.d/bombadil-lock`, `share/lock/hyprlock.conf` |
| Enter on an empty field | Nothing: it is not a try | `share/lock/hyprlock.conf` (`ignore_empty_input`) |
| Caps Lock is on | The outline of the field turns amber | `share/lock/hyprlock.conf` (`capslock_color`) |
| The lock screen crashes | The screen stays locked, with no field for a moment, and the field comes back | `bombadil-lock.service` |
| The whole desktop crashes, locked or not | Bombadil's own desktop comes back, with its keys and keyboard layout, locked once the account has a password. The new desktop can be open for a moment before the lock. The programs that were open are gone, and an ask that was running carries on | `packaging/bombadil/root/usr/share/bombadil/greetd/run-hyprland`, `share/hypr/bombadil.lua` (`bombadil-lock --again`), `bombadil-idle.service` (`--came-back`) |
| It crashes a third time in ten minutes | Hyprland's own safe mode: a yellow note, a US keyboard, none of Bombadil's keys, and a button that loads the config. This is the way to a desktop when the config is what crashes | `run-hyprland` |
| The person forgot the password | Nothing on the lock screen helps. The computer has to be restarted: an encrypted disk asks for its own password or for the recovery key, and the desktop then starts unlocked. `set a password` asks for the old one, but `sudo passwd user` in a terminal does not, because `sudo` asks for no password here | `packaging/bombadil/root/etc/sudoers.d/bombadil`, `src/bombadil/launcher.py` (`_password`) |

## 31. Closing the lid

**The person wants** to close the laptop and put it in a bag, or leave it closed on its charger and still reach it.

```mermaid
flowchart TD
    L["The lid closes"] --> S{"Is another screen connected?"}
    S -->|yes| O["The built-in screen goes off, its windows come over, nothing sleeps"]
    S -->|no| K["bombadil-key: lock, then the screen goes dark"]
    L --> W{"logind, with no other screen: on external power?"}
    W -->|no| Z["sleeps"]
    W -->|yes| R["stays awake, locked and dark"]
    R -->|"the cable has been out for a minute"| Z
    Z -->|"the lid opens"| B["the lock screen, with the light as it was"]
    R -->|"the lid opens"| B
```

1. The lid closes on battery. The session locks, the screen goes dark and the computer sleeps, whether or not something works, so it never runs hot in a bag. Sleep waits until the lock is up. The work goes on when the lid opens, as far as the network it was talking to allows. The one exception is an update that is installing its packages: the computer stays awake for the few minutes that takes.
2. The lid opens. The lock screen is there, and the light is as it was before. Without a password the desk is there.
3. The lid closes while the laptop is plugged in. It locks and goes dark, and does not sleep, whether something works or not: turns, jobs and coding sessions go on, and what reaches the computer over the network still does. Pulling the cable out of the closed laptop puts it to sleep a minute later, so that a loose plug or a charger that blinks does not end every connection to it; a cable put back within the minute changes nothing. `bombadil-lid-grace` holds the lid for that minute, and logind, which does not watch the power supply, is then made to look at it again.
4. The lid closes with another screen connected. The built-in screen goes off, its windows move to the other one, and nothing locks or sleeps. A dock plugged in under a closed lid does the same, and when the last other screen is pulled out the session locks. When nobody touches it for ten and a half minutes that screen goes dark, and then, on battery, a closed laptop without an external keyboard sleeps, locked, as if it had no screen: opening the lid wakes it. Plugged in, it stays awake.
5. The power button is for whoever wants sleep now: a short press sleeps in every one of these cases, and five seconds power off. The word `sleep` does what the short press does. While Bombadil or an update installs, all three do nothing.

[The table of the hardware page](../architecture/hardware.md#the-keys-the-lid-and-the-power-button) has every case. The rules were tested with a made-up `logind`, made-up `/sys` trees and a stand-in for Hyprland (`tests/test_key.py`, `tests/test_awake.py`, `tests/test_lock.py`, `tests/test_lid_grace.py`); no real lid has been closed. The rule for a pulled cable has a test that reads its line, and has not run.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| There is no password | The screen goes dark. On battery the computer sleeps a few seconds later than it would. Opened, it shows the desk | `bombadil-key` (`lid-close`), `share/lock/hypridle.conf` (`inhibit_sleep`) |
| agentd ends while the lid is closed over work | On external power it stays awake, because logind's own setting leaves a plugged-in lid alone whatever agentd holds. It sleeps then only where the person's own settings say that such a lid sleeps | `packaging/bombadil/root/usr/lib/systemd/logind.conf.d/50-bombadil.conf`, `src/bombadil/awake.py` (`Awake`) |
| Another program holds sleep off | On battery a closed lid sleeps all the same, unless that program holds the lid too (`handle-lid-switch`). The power button sleeps in any case, but for an install | `packaging/bombadil/root/usr/lib/systemd/logind.conf.d/50-bombadil.conf` |
| The charger blinks, or a loose plug drops it for a moment, under a closed lid | Nothing: the computer sleeps only when the power has been gone for a minute, however long nobody has been there | `bombadil-lid-grace` |
| The lid closes while the installer runs | The computer stays awake until the installer ends | `packaging/bombadil/root/usr/bin/bombadil-install` |
| The lid closes, or the power button or the sleep key is pressed, while an update installs its packages | The computer stays awake until they are in, on battery too. The word `sleep` answers `This computer stays awake: something is at work that must not stop halfway.` | `src/bombadil/updates/run.py` (`INSTALL_SCRIPT`) |
| The lid opens while its closing is still being carried out | The screen comes on. An opened lid never ends dark | `bombadil-key` (`lid-open`) |
| The screen is dark and the computer is awake | Any key brings the picture back, also when nothing is left running that turned it off | `share/hypr/bombadil.lua` (`key_press_enables_dpms`) |
| The computer cannot sleep | After the word: `This computer did not go to sleep.` | `bombadil-sleep` |
| Bombadil is being installed | After the word: `This computer stays awake: something is at work that must not stop halfway.` | `bombadil-sleep` |

## 32. Asking what works on this computer

**The person wants** to know, before the install or after it, whether their Wi-Fi, their graphics and the rest work, without knowing the name of a single part.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant H as hardware.py
    U->>P: will my wifi work
    P->>A: prompt
    A->>A: launcher: a question about this computer, no model
    A-->>P: Drawing this computer
    A->>H: read /sys, 2 s at most
    H-->>A: a row for each part: its name, a state, one sentence
    A-->>P: the picture, and one sentence on the line
```

1. The person types `this computer`, `what works on this computer`, `do i need drivers` or another of [the phrases](keys-and-timings.md#the-launcher-words). `my laptop` and `this pc` count as well. The answer needs no model and no network, so it is there on the first start, before any sign-in.
2. The line reads `Drawing this computer`, then the answer in a sentence: `Everything works here.` The picture above it has one box for each part that needs something and one box, `Everything else works` or `Everything works`, for the rest.
3. The person can ask about one part: `will my wifi work if i install`, `does the camera work here`. The picture gives that part a box of its own, and the line answers for it. On the stick the answer for a part that works ends with `, and it will once Bombadil is installed`, because the installed system has the same drivers.
4. A part that needs something says what to do next, in words that work when they are typed. Wi-Fi that is switched off says `say “turn Wi-Fi on”`. On the stick a chip that needs Broadcom's driver says `say install`, since the installer adds it, and a newer NVIDIA chip is no fault: `Everything works, and the GeForce RTX 3060 gets NVIDIA's open driver when you install.` On the installed system a missing driver says `say “install the NVIDIA driver”`, which is an ask for the agent.

`Works` means that a driver has the part and shows it to programs. Nobody has listened to the speakers. The four states and what each means are in [this computer](../architecture/hardware.md#this-computer).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The Wi-Fi chip has no driver on Linux | The part in red, with the way around it: a USB Wi-Fi adapter works, or a phone's connection over its cable | `src/bombadil/hardware.py` (`_wifi`) |
| The word `wifi` on a computer whose Wi-Fi does not work | The same sentence, in red, in place of an empty list of networks | `src/bombadil/launcher.py` (`_wifi`) |
| A switch on the laptop holds the radio off | `... is switched off by a key or switch on the laptop`. `turn wi-fi on` says the same and changes nothing | `src/bombadil/hardware.py` (`_radio`), `src/bombadil/launcher.py` (`_radio_on`) |
| The names of the parts take too long | The maker and the number stand in for the name | `src/bombadil/hardware.py` (`NAME_WAIT`) |
| The computer cannot be read | `I could not read what is in this computer.` | `src/bombadil/hardware.py` (`UNREAD`) |
| `does my code work` | It goes to the agent: only the words for a part of the computer count | `src/bombadil/launcher.py` (`PART_WORDS`) |

## 33. A black screen, and safe graphics

**The person wants** a picture on a computer that starts and shows nothing.

```mermaid
flowchart TD
    B["The screen stays black"] --> R["Restart the computer"]
    R --> Q{"The stick, or the installed system?"}
    Q -->|"the stick"| M["The menu shows for 3 seconds: take the second line"]
    Q -->|"installed"| E["Tap Esc until the menu shows: take the third line"]
    M --> S["Bombadil (safe graphics)"]
    E --> S
    S --> D["The desktop, on the picture the firmware set up"]
    D --> A["Type: this computer"]
    A --> F["The line says: safe graphics, or the driver the install adds"]
```

From the USB stick, the first thing the computer does is copy the system into its memory. The screen says `Copying rootfs image to RAM...` and can stay like that for up to three minutes with a slow stick. Wait that long before you switch it off.

1. The computer starts and the screen stays black. The person holds the power button until it is off and starts it again.
2. On the USB stick the menu shows for three seconds, `Bombadil` and `Bombadil (safe graphics)`. The person takes the second with the arrow keys and Enter. On an installed computer the menu is hidden, and an encrypted disk asks for its password first, as at every start. The person types it, presses Enter and taps Esc again and again until the menu shows, then takes the third line. With no password the tapping starts at the maker's logo, where some laptops, ASUS and HP among them, open their own menu with Esc. Without any tapping the menu also shows by itself for ten seconds at the start after one that did not reach the desktop (not on a new install, whose starts are counted only once one has got far enough to say so), and after two such starts in a row the computer goes back by itself unless another line is picked ([flow 36](#36-a-start-that-does-not-work)). F4 is not the key: at power-on a Samsung laptop gives it to Samsung Recovery, which can erase Windows.
3. The desktop comes up without any graphics driver. It is slower, has one resolution, and its brightness cannot be changed. Everything else is there: the same files, the same undo, the same agent.
4. The person types `this computer`. On the stick the line says which driver the install adds for a newer NVIDIA chip. In every other case it says that the graphics chip `runs in safe graphics, so it is slower`: the driver may be there and is only kept out, so it does not guess at one that is missing. On an installed computer the next ask is the agent's, for example `install the NVIDIA driver`, or `undo` when a change brought the black screen.
5. A normal restart uses the normal line again. Nothing remembers the choice.

Both entries were picked from their menus and started in a virtual machine, and the desktop came up in the firmware's one resolution: the stick's after the image had copied itself into memory, the installed system's on an encrypted disk with NVIDIA's driver installed. The keys were tried again in GRUB 2.16's emulator with an encrypted test disk and a `grub.cfg` laid out as an installed one, where the disk is opened before the menu's second: Esc after the password, Esc tapped from power-on and Esc tapped at the question each show the menu, and F4 tapped before the password and at the question shows nothing.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The installed system's menu has no such line | The install said so: `the boot menu has no working safe graphics entry; everything else is in place`. The stick has its own | `packaging/bombadil/root/usr/bin/bombadil-install` (`verify`, `safe_entry`), `packaging/bombadil/root/etc/grub.d/11_bombadil_safe_graphics` |
| The graphics driver is only slow to start | A dark screen for up to 8 seconds longer, then the desktop. `journalctl -b -u greetd` says how long it waited | `packaging/bombadil/root/usr/share/bombadil/greetd/wait-for-graphics` |
| NVIDIA's driver does not listen to `nomodeset` | The entry keeps its modules out by name, so safe graphics is without it too | `packaging/bombadil/root/etc/grub.d/11_bombadil_safe_graphics` |
| The menu itself does not show | The computer has not started from the stick: Secure Boot has to be off, and it has to start in UEFI mode | [Known gaps](../architecture/hardware.md#known-gaps) |

## 34. Connecting headphones

**The person wants** to hear the computer in their Bluetooth headphones, or to use a wireless mouse.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant L as the launcher
    participant D as the details drawer, bluetui
    U->>P: bluetooth
    P->>L: the word
    L->>L: is there an adapter, and does it work?
    L->>D: bluetui --ascii
    L-->>P: Opened Bluetooth.
    U->>D: search, choose the headphones, pair and connect
    U->>P: volume up, or the key on the keyboard
```

1. The person types `bluetooth`. The line reads `Opening Bluetooth`, then `Opened Bluetooth.`, and the details drawer holds `bluetui`, a terminal program that lists the devices this computer knows and the ones it finds.
2. The person puts the headphones into pairing mode, searches, chooses them, and pairs and connects. The list and its keys are `bluetui`'s own, and Bombadil adds nothing to them.
3. Once the headphones are connected PipeWire can play to them. The volume keys and `volume up` change the default output, whichever that is, and `what's playing where` draws where the sound goes.
4. When Bluetooth is off, `turn bluetooth on` switches it on, waits up to four seconds for the adapter, and opens the same list.

The word and its answers were tested with a made-up `/sys` and a stand-in for `bluetui` (`tests/test_launcher.py`). No device has been paired with Bombadil.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The computer has no Bluetooth | `This computer has no Bluetooth.` | `src/bombadil/launcher.py` (`_bluetooth`) |
| Bluetooth is switched off | In red, that it `is switched off: say “turn Bluetooth on”`, or that a key or a switch on the laptop holds it off | `src/bombadil/hardware.py` (`_radio`) |
| The Bluetooth service is not running | `Bluetooth did not open: its service is not running.` The package switches `bluetooth.service` on once, at the install or the first update that brings it | `src/bombadil/launcher.py` (`_bluetooth`) |
| The headphones connect and stay silent | Nothing says so: `this computer` tells only that the adapter works. `what's playing where` shows where the sound goes | `src/bombadil/sysmap.py` |

## 35. Updating the computer

**The person wants** the computer up to date, to see it happening, and to be able to take it back.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant B as bombadil-update
    participant S as install unit
    U->>P: update
    P->>A: prompt
    A->>A: restore point
    A->>B: run
    B-->>A: Looking, Downloading, record: phase
    B->>S: pacman -Syu
    S-->>B: its lines, then its exit status
    B-->>A: Updating..., the closing line, record: receipt
    A-->>P: turn_end with offers (Restart)
    U->>P: tap Restart, or Undo
```

1. The person types `update` in the pill, presses `Update now` on the card of updates (the word `updates`, or **Show** beside the count on the quick settings), or has said `keep it updated every Sunday night`. No model is asked. The turn is called `Update` and the line reads `Saving a restore point`. It runs alone: while anything else runs it waits as a chip, and asks typed while it runs wait as `after the update`.
2. The line counts through the work: `Looking for updates`, `Downloading Chromium, 12 of 214`, `Updating the kernel, 103 of 107`, `Finishing up, 3 of 23`. No terminal or pacman screen shows.
3. The turn ends with one line, such as `Updated 214 things: Chromium, Hyprland and 4 security fixes. Restart to finish: new kernel.`, a `Restart` button when one is due, and `Undo`. When only Bombadil's own services need the new version it ends `Updated Bombadil. Restart Bombadil to use its new version; the computer stays on.`, with `Restart Bombadil`, which starts them again and leaves coding sessions and remote control running. `Details` groups the apps, the security fixes, Bombadil, the system and the rest by old and new version.
4. A note from Arch that asks for a step about something on this computer gets a turn for the agent first, `Update: the step Arch asks for`, which begins `Arch says a step is needed first: <headline>. Doing it.`. The update follows only if the step was done. New default settings, programs from the AUR and setup steps that failed get a turn afterwards, `Update: what is left to do`. They share the restore point, so one `Undo` takes back all of it.
5. `Undo`, `Restart and go back` or `undo` restores the point from before the update; a restart applies it. When something else was done since (other turns, packages, settings), `Restart and go back` says it first, keeps its name on the button, and does it when pressed again.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| Esc while downloading | `The update stopped before anything was installed.` with `Finish it` | `src/bombadil/updates/run.py` (`download`), `src/bombadil/agentd.py` (`_update_over`) |
| Esc while installing | `Finishing the install first: stopping halfway could leave this computer unable to start`; the update goes on and the end has `Restart and go back` | `src/bombadil/agentd.py` (`stop`), `src/bombadil/updates/run.py` (`install`) |
| Esc while Arch's signing keys install | The keys finish and nothing after them starts: `Stopped after updating Arch's keys. Nothing else was updated.` | `src/bombadil/updates/turn.py` (`stop_is_due`) |
| `undo`, `redo`, `restart` or `shut down` during the install | `The update is installing. It takes a few minutes; try this when it has finished.` | `src/bombadil/agentd.py` (`local`) |
| The servers cannot be reached | `I could not reach the package servers, so nothing was changed.` | `src/bombadil/updates/run.py` |
| A download fails | `The update could not download: <why>. Nothing was changed.` | `src/bombadil/updates/run.py` (`download`) |
| The install fails | `The update failed after 84 of 214: <why>. Undo goes back to before it.` with `Finish it` and `Restart and go back` | `src/bombadil/updates/run.py` (`failed`), `src/bombadil/updates/turn.py` (`offers`) |
| There is no room on the disk | The line says how much it needs and how much is free; nothing is downloaded | `src/bombadil/updates/run.py` (`pacman_updates`) |
| The battery is under 20% and nothing is plugged in | `The battery is at 6%. Plug this computer in, then update.` None of the system's packages is installed, also when it ran down during the download (Arch's keys may be in by then). Apps from Flatpak alone do not wait for the battery | `src/bombadil/updates/run.py` (`enough_power`) |
| A driver that this computer builds itself does not build for the new kernel | `... 1 setup step failed (Install DKMS modules): see Details before you restart.` with `Restart and go back` first | `src/bombadil/updates/run.py` (`DKMS_FAILED`) |
| An undo is waiting for a restart | `An undo is waiting for a restart. Restart first, then update.` | `src/bombadil/updates/run.py` (`undo_waiting`) |
| Arch asks for a step and the AI is resting, signed out or offline | `Arch says a step is needed first: <headline>. The update waits until <when>.` with `Update anyway`. It runs when the AI is ready | `src/bombadil/updates/turn.py` (`waits_line`), `src/bombadil/agentd.py` (`_until_ready`) |
| The step needs the person, is stopped, or fails | The update does not run; the line has what the person must decide, with `Update anyway` | `src/bombadil/agentd.py` (`_update_over`, `_next`) |
| Arch still asks for a step after it | `Arch still says a step is needed: <headline>. The update did not run.` with `Update anyway`; there is never a second turn for it | `src/bombadil/agentd.py` (`_update_over`) |
| New settings or AUR programs are left and the AI is not ready | `Updated 3 things, including Chromium. The rest waits until <when>.` | `src/bombadil/agentd.py` (`_update_over`) |
| `Restart Bombadil` pressed while a task runs or is about to | `Something is still running or waiting. Restart Bombadil once it is done.`, then `Restart Bombadil to use its new version, once what runs is done.` with the button, which waits above the pill | `src/bombadil/agentd.py` (`_restart_bombadil`, `_ask_reload_later`) |
| `Restart Bombadil` pressed while something waits for the AI | `A step waits until <when>, and restarting Bombadil drops it. Press Restart Bombadil again to restart without it.` for a step of the update; `Your ask waits until …` or `2 asks wait until … drops them.` when it is something you typed, and `Your ask and a step of the update wait until …` when both do. The second press restarts | `src/bombadil/agentd.py` (`_restart_bombadil`) |
| An earlier update's restart has not happened yet and the next one changes only Bombadil's services | `... Restart to finish: Bombadil's new version.` | `src/bombadil/updates/run.py` (`restart_owed`) |
| A setup step fails (`pacman` still ends well) | `... 1 setup step failed (<step>): see Details before you restart.` with `Restart and go back` first and the restart not urged | `src/bombadil/updates/run.py` (`finish`), `src/bombadil/updates/turn.py` (`offers`) |
| Esc while apps from Flatpak update | `Stopped before the apps from Flatpak finished. The system itself is updated.` | `src/bombadil/agentd.py` (`_update_over`) |
| An app from Flatpak does not update | It is not counted, and the line says `1 app from Flatpak did not update: see Details.` | `src/bombadil/updates/run.py` (`flatpak`) |
| An update is already running or queued | `An update is already running.` | `src/bombadil/agentd.py` (`_queue_update`) |
| The turn is lost while pacman installs | The install goes on; the next `update` follows it | `src/bombadil/updates/run.py` (`attach`) |
| agentd stops while it looks | `Looking for updates` goes. The word `updates` looks again | `shell/PillState.qml` (`lost`) |
| The computer is the live stick | `This is the live system. Install Bombadil to disk to get updates.`, for the word and for **Show** on the quick settings | `src/bombadil/updates/run.py` (`run`), `src/bombadil/agentd.py` (`_updates_card`) |

## 36. A start that does not work

**The person wants** the computer to come back after a change that stopped it from reaching the desktop, without having to know what to type.

```mermaid
flowchart TD
    A["A change, then a start that never reaches the desktop"] --> B["The person starts the computer again"]
    B --> C["The menu shows for 10 seconds, the usual entry first"]
    C --> D{"Did the desktop come up?"}
    D -->|"yes"| OK["Nothing more happens"]
    D -->|"no, start it again"| E["The menu shows with the newest change already chosen"]
    E --> F["Nobody presses a key: the computer goes back to before it"]
    F --> G["The desktop, with one line above the pill"]
```

[The architecture page](../architecture/recovery.md) has how the starts are counted and how the system is put back.

1. The person asks for something that changes the system, say `install the NVIDIA driver`. The turn saves a restore point first, as every turn does, and the boot menu's list of the newest changes is written from those. Nothing new shows.
2. At each start GRUB counts it, on an encrypted disk after the password. When the desktop has been up for 15 seconds (90 with no screen) the start is marked as one that worked, the count goes back to zero, and the person sees nothing.
3. Suppose the screen never reaches the desktop. The person starts the computer again. The boot menu shows for 10 seconds, with the usual entry first and under it the ways back: `Go back to before:` and the change (up to three of them), `Go back to the last start that worked (<day and time>)` and, when there is one, `Go back to an earlier start (<day and time>)`. Doing nothing starts as usual.
4. If that start does not reach the desktop either, the next one shows the menu for 10 seconds with the newest change already chosen, so doing nothing takes it back. With no change since the last start that worked, that start is the one chosen.
5. The computer goes back. Only the system does: the home folder keeps its files, and the system that was there is kept as `@.undone-<time>`.
6. The desktop opens with one line above the pill, for example `Bombadil did not start, so it went back to before “install the NVIDIA driver”. Your files stayed as they are.` It stays until the person puts it away with `×`, comes back if other lines pushed it off, and is said again at the next start until then. If something that runs on its own could do the change again, it is paused and the line ends `Paused in Autopilot: <titles>.` (two titles at most, cut to fit, then `and N more`): a routine whose run changed the system in what was taken back or was cut off there, and a routine or a command of its own that was set up since. A reminder is left alone. What could not be paused is named first, `Could not pause: <titles>.`, and tried again at the next start. The person resumes what was paused in `autopilot` when they want it. With the next thing the person asks, the model is told what happened, which asks had their system changes taken back and what was paused. An `undo` before a new turn first puts back the files of the turns that were taken back, a turn at a time, and then goes one turn further back.
7. If it still does not start, the last start that worked is chosen by itself. After that the menu waits 30 seconds and the person chooses.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| Going back does not work | The system starts as it was, and the line says `Bombadil did not start, and going back to an earlier state did not work. Your files are as they were.` (`Going back to an earlier state did not work. Your files are as they were.` when the person chose the entry) | `packaging/bombadil/root/usr/lib/initcpio/bombadil/recover`, `src/bombadil/recovery.py` (`note_line`) |
| The power went while an update installed and the system's kernel is gone | The menu shows for 10 seconds at the next start and the computer goes back to before the update by itself | `packaging/bombadil/root/etc/grub.d/12_bombadil_recovery` |
| No start has worked yet, so there is nothing to go back to | The menu shows with the usual entries alone, for 10 seconds and later 30 | `packaging/bombadil/root/etc/grub.d/12_bombadil_recovery` |
| The computer is shut down or restarted on purpose in the first 30 seconds | That start is not counted. Holding the power button until it is off is counted | `src/bombadil/recovery.py` (`forgive`) |
| A start in safe graphics reaches the desktop | It is neither a failed start nor a good one: the count goes back to zero, the last good start stays as it was, and the menu keeps offering the change that broke the picture | `src/bombadil/recovery.py` (`watch`), `packaging/bombadil/root/etc/grub.d/11_bombadil_safe_graphics` |
| The screen stays dark although the compositor, the bar and agentd run | The start counts as one that worked and nothing goes back by itself. Tap Esc at the next start for the menu ([flow 33](#33-a-black-screen-and-safe-graphics)) | `src/bombadil/recovery.py` (`look`) |
| The person does not want this | `sudo bombadil-boot off` (until `sudo bombadil-boot on`), or `recovery = false` in either config file: nothing is counted and no way back is offered | `src/bombadil/recovery.py` (`enabled`) |
| What broke is in the home folder, say the person's own Hyprland setting | The computer goes back all the same and still does not start, because the home folder is not rolled back. `sudo bombadil-rollback undone` puts the newer system back | `packaging/bombadil/root/usr/bin/bombadil-rollback` |

## 37. The recovery key, once

**The person wants** a way into their own disk if they forget the password, written down somewhere that is not this computer.

```mermaid
sequenceDiagram
    actor U as person
    participant B as the bar
    participant A as agentd
    participant K as bombadil-recovery-key
    B->>A: bar, at the start
    A->>K: status and show, five seconds later
    K-->>A: the key and its QR code
    A-->>B: recovery_key
    B-->>U: the card, I saved it and Later
    U->>B: I saved it
    B->>A: recovery_saved
    A->>K: saved, which deletes the copy
    A-->>B: the card folds and a line says so
```

1. An install with a password shows the key at its end ([flow 13](#13-install-to-disk)) and keeps a copy inside the encrypted disk until the person says it is saved.
2. On a start of the installed system, five seconds after the bar connects (so that the welcome line comes first), a card opens above the line, so a question the line asks keeps its answers under it: `Your recovery key`, what it is for, a QR code of it, the key in eight groups of eight letters on four lines, joined by hyphens exactly as it is typed, `I saved it` and `Later`, and under them `Say “new recovery key” to make a fresh one.` A photo of the card with a phone counts. The card takes no keyboard: the pill keeps it.
3. The card is not on screen while a turn runs (so no screenshot catches it), during a sign-in, while the name card is up, under a full-screen window, or while the Widgets card or a Noticed card kept up is showing. It comes back when those end. On a short screen (768 px) a list or a picture above it, such as the day, takes what this card leaves and scrolls. This card waits until the other is closed where that is too little (a full day under about 660 px, or about 740 px while a meeting is on the line). It also waits for a message or a task card, which is never made smaller, on any screen under about 1370 px, where this card, that one at its tallest and the line might not all fit, so nothing moves under you while you write in it.
4. `I saved it` deletes the copy, folds the card and says `Saved. Say “new recovery key” to make a fresh one later.` The card does not come back by itself.
5. `Later` folds the card and says `Your recovery key stays on this computer until you say you saved it. Say “recovery key” to see it.` It comes back at the next start.
6. The words bring it back ([flow 11](#11-the-launcher-words-and-completing-with-tab)). `recovery key` (also `show recovery key`, `show my recovery key` and `my recovery key`) reads `Looking for your recovery key`, then `Your recovery key is on the card.`, or `You saved your recovery key. Say “new recovery key” to make a fresh one.` `new recovery key` (also `make a new recovery key`) makes a fresh one at once, with no question: the card says `Your new recovery key`, and the line `New recovery key on the card. The old one no longer opens the disk.` Either way the card above the line makes room for it (a box you are in, or have typed in since it came up, stays, and this card shows once it is closed).

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The disk has no password, or this is the USB stick | No card. The words answer `This disk is not encrypted, so there is no recovery key.` | `src/bombadil/recovery_card.py` |
| The saved copy cannot be deleted | The card stays and says `Could not delete the saved copy. Try again.` | `src/bombadil/recovery_card.py` (`handle`) |
| A new key cannot be made | A red line with the reason, for example `The disk's key file is missing, so a new recovery key cannot be made.` | `src/bombadil/recovery_key.py` (`new`) |
| `new recovery key?` with a question mark | It goes to the model as a question, as `restart?` does, and no key is made | `src/bombadil/launcher.py` (`NOT_ASKED`) |
| The words are typed while a turn runs | The line says the key is on the card, and the card shows when the turn ends | `shell/RecoveryCard.qml` (`shown`) |
| They are typed while the browser is the person's, or a button there waits for them | `Your recovery key is on the card when you are done with the browser.`, and the card shows when the row goes | `shell/RecoveryCard.qml` (`shown`), `src/bombadil/recovery_card.py` (`_after_turn`) |
| The words come from an agent's turn | `The recovery key is yours to see. It cannot be asked for from an agent's turn.` | `src/bombadil/agentd.py` (`handle`) |
| The password is forgotten and the key was never saved | The copy on the computer is inside the encrypted disk, so it cannot be read | [the recovery key](../architecture/recovery.md#the-recovery-key) |
## 38. The machine works in the browser, and the person takes the wheel

**The person wants** something done on a web page, such as a token made, a form filled or a message written where it is to be sent, without doing the clicking, and to be able to put their hand on the mouse at any moment and have it be theirs.

```mermaid
sequenceDiagram
    actor U as person
    participant P as the pill
    participant A as agentd
    participant B as browser service
    participant W as the page in the panel
    U->>P: make me a token for the backup on example.com
    A->>B: open, look, click, type
    B->>W: the frame, the pointer glides, then the press
    A-->>P: Clicking “Generate token” on example.com
    U->>W: moves the mouse over the page
    W-->>B: a move the machine did not make
    B-->>A: the person has the browser
    A-->>P: the row, You have the browser, Continue, Done
    A-->>P: the turn's last line says what is left
    U->>P: Continue
    P->>A: the prompt continue
    A->>B: a new hand, and it looks at the page first
```

How it is built, which buttons are the person's and why it is shaped this way are in [Browser hands](../architecture/browser-hands.md); this flow is the person's side of it. It is code with tests: the service and the page side ran in a real headless Chromium and the row in the real `PillState`. On 2026-12-25 the takeover, `Continue`, `Done`, the stop at Send, the sign-in and reduced motion were also tried on a Hyprland desktop in an emulated virtual machine, with a stand-in for the model. Real hardware, live sites, a turn with a live Claude or Codex, touch and several monitors are not yet tried, so there the steps below are what the code does.

1. The person asks in the pill, in their own words. The turn starts like any other ([flow 3](#3-asking-for-something)). When it needs a page, the browser panel slides in on a tab of the machine's own, and a 3 px orange frame lies round the page for as long as the machine works in it. The line reads `Opening example.com`, then `Looking at example.com`.
2. Before each press the pointer glides to the button in 0.35 s, a ring goes round it and a label says what is about to happen (`Click: Generate token`, `Type: Token name`). The press comes 0.18 s after the pointer has arrived. The line says the same: `Clicking “Generate token” on example.com`, `Filling “Token name” on example.com`. The person's own mouse is not moved: the pointer on the page is drawn there. A button at the foot of the page, where the pill is, is scrolled up first, so that the pointer and the label are not behind the bar (the last 110 px count as covered, and a page at its end can scroll no further).

   ![The machine at work on a page of access tokens: an orange frame round the page, and the orange pointer on a button, labelled Click: Generate token. The line above the pill says the same.](../screens/browser-hands/working.png)

   *The machine has the browser: the frame, the pointer, the ring, the label and the line.*

3. **A button that reaches other people is the person's.** At a Send, a Post, a Pay or a Submit the pointer goes to the button and stays there, labelled `Yours: Send`, and the row above the pill reads `Yours: Send` with `Continue` and `Done`. The machine presses nothing. It does what else is left on that page, does not leave it, and ends with a line that says it is ready. A press on the words of the row brings the browser panel back when Details or another panel has come in front of it, and changes nothing else. The person presses the button themselves, on the page, or leaves it. `send it` typed in the pill answers `Sending is yours. It's under the pointer.` and opens no window ([flow 15](#15-mail) has the same words for mail).

   ![A message the machine has written in a page, with the orange pointer resting on its Send button and the label Yours: Send. The row above the pill reads Yours: Send, with Continue and Done.](../screens/browser-hands/yours.png)

   *The message is written and not sent. The frame is still there, because the machine still has the browser.*

4. **The person takes the browser by using it.** Moving the mouse 8 px over the page, a click, a key, the wheel or a touch is enough, and so is typing an address, Back, Reload, putting the panel away, closing the tab or going to another one. Nothing has to be said first. The machine stops in the middle of what it did, the frame fades in 0.25 s, the pointer goes (one that waits on a button stays), the line reads `You have the browser` once, and the row reads `You have the browser` with `Continue` and `Done` (a tab that was closed leaves no row, because there is no page to give back). The turn does not end there: it finishes what it can do without the browser and closes with a line that says what is left. If a click of the machine's had already gone out when the person reached for the page, the machine is told so at once, and once more with the next ask, so that it looks before it does the same thing twice. While the page is the person's, or a button on it waits for them, a link that a turn or a job wants to open stays closed, and the agent's `hide_panel` is refused.

   ![The page of access tokens after the person moved the mouse: no frame and no pointer of the machine's, and above the pill the row You have the browser, with Continue and Done](../screens/browser-hands/taken.png)

   *The page is the person's again. The line above the row is the last one of the turn: `The name is in. Say continue to go on.`*

5. The machine hands it over by itself, with the same row, at what only the person can do: a sign-in, a code sent to their phone, a picture puzzle, a card number, a file to choose, a document other people see change as it is typed in, or a question the page asks in a box of its own. The turn's last line then ends like `Sign in, then say continue.`
6. The person says `continue` or presses `Continue`, which is the same word sent for them. While it waits behind a running turn or runs, the chip is gone, so one press is one `continue`. The row goes when the turn starts. The machine is told which pages the person went to, which buttons they pressed there and what of its own had already gone out, never what they typed, and it looks at the page before it does anything.
7. `Done` ends it with nothing to go on with: the row goes and the page stays as it is. Any other sentence the person types after they took the page is a new ask and also gives the browser back, because what they say next is what they want done. An ask that was already waiting when they took it does not: they said it before they reached for the page, so it runs without the browser and the row stays. A turn that a coding session or an app asked for does neither, and it cannot use the browser while the person has it, and neither can what an update asks the agent to do. A routine's turn, and what goes with its update, never uses it, because nobody watches ([flow 28](#28-tell-me-when-it-is-done)).

The hands are for the page in front of the person and for nothing they cannot see: the machine works only in the tab that is showing. Undo does not reach into a site. The restore point of the turn takes back files on this computer and not what was pressed on a page, which is why the buttons that cannot be taken back are left to the person.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The browser service is not running | Nothing in the panel. The agent gets `The browser service is not running.` and says so in its answer, or does the work another way. systemd starts the service again after 2 s | `src/bombadil/browserd/client.py` (`DOWN`), `packaging/bombadil/root/usr/lib/systemd/user/bombadil-browserd.service` |
| The service starts again in the middle of a turn | The frame and the pointer go. The agent is told `The browser service started again. Look at the page again.` and goes on with a new hand; a browser the person had is still theirs for the rest of that turn | `src/bombadil/browserd/tools.py` (`_act`, `_lost`, `RESTARTED`) |
| A page changes nothing when a button is pressed | The line goes on. The agent is told that nothing on the page seems to have changed, or that something else on the page may have been in the way | `src/bombadil/browserd/tools.py` (`HAPPENED`) |
| The name of a button cannot be read | The pointer stays on it and the label and the row read `Yours: this button`. The closing line says where it is: `Press the button under my pointer, then say continue.` | `src/bombadil/browserd/leaving.py`, `src/bombadil/browserd/tools.py` (`THIS_BUTTON`) |
| The table of buttons has a mistake in it (`share/bombadil/leaving.toml`, after somebody edited it) | Every button is the person's until it is mended: the machine points and presses nothing | `src/bombadil/browserd/leaving.py`, `share/bombadil/leaving.toml` |
| A button that sends has a harmless name | The machine presses it. The guard goes by names and by what a form is for, and an honest page has honest names; it is a check and not a wall | `src/bombadil/browserd/leaving.py` (`click`), [security model](../security-model.md) |
| The panel slides in and the page scrolls under a mouse that lies still | Nothing: a mouse that has not moved on the screen takes nothing over, and moves in the first 1.2 s after the panel came up do not count | `src/bombadil/browserd/hands.py` (`_moved`, `GRACE_S`) |
| The compositor is slow to say whose a move was | The machine presses and types nothing until it knows, for 1.5 s at most. Then the page's own numbers decide | `src/bombadil/browserd/hands.py` (`_sure`, `SURE_S`) |
| The page puts something else under the pointer just as the press comes | Nothing is pressed: the page never gets that press. It is tried again, four times in all, and then the agent is told `The page did not keep still, so nothing was pressed. Look again.` | `src/bombadil/browserd/handpage.py` (`meets`), `src/bombadil/browserd/hands.py` (`_pressed_on`) |
| A list on the page was filled anew, and the button the machine meant is called something else | It is not pressed. The agent is told `That is something else now. Look again.` | `src/bombadil/browserd/handtab.py` (`is_other`) |
| The person bumps the mouse and did not mean to | The row comes up all the same. `Continue` gives it back | `shell/WheelRow.qml` |
| Stop, or Esc, while the machine works in the page | The press that was on its way is not made, the frame goes, and the line reads `Stopped while ...`. Nothing in the page is taken back. A browser the person already has stays theirs | `src/bombadil/agentd.py` (`stop`), `src/bombadil/browserd/tools.py` (`Broker.stop`) |
| `stop` with nothing running and the row up | The row goes and the machine's pointer with it, as with `Done` | `src/bombadil/browserd/tools.py` (`Broker.stop`) |
| The person walks away with the browser | The row stays for half an hour. After that it goes, and a later `continue` is an ordinary turn that is still told what they did. A button that waits (`Yours: Send`) waits half an hour too, counted from the end of its turn | `src/bombadil/browserd/hands.py` (`WHEEL_S`), `src/bombadil/browserd/tools.py` (`WHEEL_S`) |
| The person presses the wanted button after the turn has ended | The row and the pointer go by themselves, and the next turn is told they pressed it | `src/bombadil/browserd/tools.py` (`_learn`, `_note`) |
| Another panel, such as Details, is in front of the browser while the row is up | A press on the row's words brings the browser back | `shell/WheelRow.qml`, `src/bombadil/agentd.py` (`_show_browser`) |
| A usage limit or a lost sign-in cuts the turn off in the middle of its work in a page | It runs again by itself, is told that it had been clicking or typing on a page, and looks before it does it again. A browser the person has by then stays theirs | `src/bombadil/agentd.py` (`_was_done`, `_keep_cut`) |
| The button that waited is gone from the page, and nobody was seen to press it (sent with a key, or thrown away) | After 1.5 s the row and the pointer go. The next turn is told that it may have been sent all the same, so the agent looks before it does it again | `src/bombadil/browserd/hands.py` (`_vanished`), `src/bombadil/browserd/tools.py` (`_note`) |
| Slack or a calendar is being connected in the browser just then | The agent is told the hands stay off it, and ends with a line such as `Say continue when it is connected.` The setup goes on ([flow 21](#21-connecting-a-service)). Two minutes after the setup last used its tab it is an ordinary one again | `src/bombadil/browserd/tools.py` (`BUSY`), `src/bombadil/browserd/service.py` (`SETUP_S`) |
| A routine, or what goes with its update, needs a page in the browser | Nothing in the panel: it runs with nobody watching, so the browser tools refuse it. The agent reads public pages another way and its closing line, which While you were away shows, says what needs the browser | `src/bombadil/browserd/tools.py`, `src/bombadil/agentd.py` |
| The agent has read mail, messages or a page, and wants an address that came from nowhere the person can point to | It does not open. The agent is told to search for it or to ask for the address. What the agent types into a page is not held to this: the person sees each word go in | `src/bombadil/browserd/tools.py` (`RULE_5`, `Talk.may`) |
| agentd is gone | The row goes with the socket. The service lets go of the page within 45 s of the last time it was asked | `shell/PillState.qml` (`lost`), `src/bombadil/browserd/hands.py` (`LEASE_S`) |

Tests: `tests/test_hands.py` (the hand against stand-ins), `tests/test_hands_chromium.py`, `tests/test_hands_takeover.py`, `tests/test_hands_page.py` and `tests/test_hands_guard.py` (the acts, the takeover, what is read and hit, and the guard, in a real headless Chromium), `tests/test_leaving.py` (which buttons are the person's), `tests/test_browser_tools.py` (what the agent is told, and rule 5), `tests/test_agentd_browser.py` (a turn, `continue`, `send it`, Stop), `tests/test_wheel_qml.py` (the row in the real bar's code), and ten checks of the VM smoke that no one has run on an image yet ([ISO and install](../architecture/iso-and-install.md)).

## 39. Jotting a note

**The person wants** to keep a thought while a meeting, a lecture or anything else is going on, without leaving it.

```mermaid
sequenceDiagram
    actor U as person
    participant B as the bar
    participant A as agentd
    participant C as bombadil-connect
    participant F as ~/Notes
    U->>B: note: Leo owns the empty state, Enter
    B->>A: prompt
    A-->>B: local, start: Noting it
    A->>C: events, 0.8 s at most
    C-->>A: the meeting that is on
    A->>F: append one line
    A-->>B: local, done: Noted in Design review. with Undo
    U->>B: Undo, or type undo
    A->>F: take that line out again
    A-->>B: Took it out of Design review.
    U->>B: type redo
    A->>F: append that line again
    A-->>B: Noted in Design review again. with Undo
```

1. The person taps Super and types `note:` and the thought. The grey `↵ your notes` shows that the words stay on the machine. Enter.
2. The line reads `Noting it`, then `Noted in Design review.` with `Undo`. The meeting is the one that is on, or the one that begins or just ended within five minutes; with none, or when the calendar does not answer in under a second, the line reads `Noted in today's notes.` No model is asked, so it works offline and while the AI rests, and also while a turn is running: the answer then shows over the turn's line for up to eight seconds, with its own `Undo`.
3. `note` alone shows the notes in the drawer: the meeting's, else today's, else the meeting file of today written last (`Esc` closes it). The files are in `~/Notes`, one for each meeting and one for a day, plain Markdown.
4. `Undo` under the answer, or `undo` typed right after it, takes exactly that line out again. Right after means before anything else is typed or pressed, before a turn starts or ends, and within five minutes; a turn that was already running goes on. After that, `undo` is the machine's again.
5. `redo` typed right after that writes the line again, with its `Undo`, and the machine is not touched. A note written while a turn runs is not the turn's: undoing that turn leaves the note where it is and says so.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| `~/Notes` cannot be written (a full disk, a file where the folder should be) | A red line, `Could not write that note: <reason>.`, and nothing is claimed to be kept | `AgentD._note` |
| Someone changed the line that was written, then `Undo` | `Could not take that note back: the note changed since it was written.` The file is left as it is | `notes.take_back` |
| `note` with no note yet today | `No notes yet today. Type note: and a line.` | `Launcher.open_notes` |
| `Undo` under a note's line after agentd was restarted | `Could not take that note back. “note” opens the file.` | `AgentD._note_press` |
| `note:` typed by an app, or sent by a coding session or a turn's process | It is that caller's ask and goes to the agent, not into the person's notes | `launcher.match`, `AgentD.handle` |

See [notes](../architecture/notes.md) for the files, the choice of meeting and the Undo, and [undo for your own files](../architecture/home-undo.md) for undo and redo of everything else.

## 40. Reading a long answer

The person asks something that wants more than a line, such as how to set up a nightly backup, and reads it while doing it.

```mermaid
sequenceDiagram
    actor U as person
    participant B as bar
    participant A as agentd
    participant P as reading panel
    U->>B: how do I back up my photos every night?
    A-->>B: turn_end with closing and more
    B-->>U: the first sentence, with Read
    U->>B: Read
    B->>P: open at that answer
    P->>A: conversation
    A-->>P: asks and whole answers
    U->>P: Copy on a code block
    P->>A: conversation_copy
    A-->>P: conversation_copied
    U->>P: close
```

1. The answer arrives. The line shows its first words, without any marks, and `Read`. It stays until it is read, the next ask or a waiting notice.
2. `Read`, a tap on the line or the word `chat` slides the panel in from the right and the windows make room (a narrow screen is covered instead). The answer is in view with its headings, lists and code blocks. Older asks are above it, under the day they were asked, and `Show earlier` reaches further back.
3. `Copy` takes the whole answer, or one code block, and says `Copied`. `Reply` puts `to: <the ask>` on the pill, and the next words go to that answer. `What it did` unfolds each step with its command.
4. The panel stays open while the person clicks and types elsewhere. `×`, `Esc` (in the pill or the panel) or `close chat` puts it away.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| A full-screen window is up when the answer lands | No `Read`; `Details` opens the drawer | `shell/PillState.qml` |
| The answer is from before a restart, a new login or a change of AI | A line says Bombadil started fresh there; `Reply` still works and sends the old ask and answer along | `conversation.about` |
| A turn failed | The entry reads the plain error in red; there is nothing to copy | `conversation.entry` |
| The turn's log was removed | `What it did` says the record is gone | `conversation.steps` |
| `wl-copy` is missing or fails | The button reads `Could not copy` | `notifications.copy_text` |
| The panel cannot be loaded | No `Read`; `Details` opens the drawer as before, and the bar works on | `shell/shell.qml` |

See [the reading panel](../architecture/reading-panel.md) for how it works.

## 41. Changing a setting

**The person wants** the music quieter, the hotel network joined or the laptop to stay awake on its charger, without asking anybody and with or without a network.

```mermaid
sequenceDiagram
    actor U as person
    participant B as the bar
    participant A as agentd
    participant M as the machine
    U->>B: click the clock
    B->>A: settings get quick
    A->>M: read
    A-->>B: settings state
    U->>B: the Wi-Fi tab, a network, its password
    B->>A: settings connect
    A->>M: nmcli, the password on its input
    A-->>B: settings state, connected or why not
    U->>B: Esc
```

1. The person clicks the clock, or types `settings`, `wifi`, `sound`, `brightness`, `display`, `battery` or `power`. The card opens above the pill, at the tab the word means, and no model is asked.
2. A slider or a switch acts while it is moved. What did not take is one sentence at the top of the card.
3. On **Wi-Fi**, a press on a network joins it. One that needs a password asks in the row, a kept one too when the password it has no longer works, and the line under the name reads `Connecting…` until it is `Connected`. **Wi-Fi settings…** opens `nmtui` in the drawer for a hidden network.
4. On **Power**, **Stay awake** and **Sleep** say what a closed lid does, plugged in and on battery, and the last row when an unused laptop sleeps.
5. **Restart** and **Shut down** ask once more on the button; the second press within four seconds does it.
6. Esc, the **×** at the foot of the card, the clock again, a click elsewhere or typing in the pill puts the card away, and so do five minutes with nobody there.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| A wrong password | `That password did not work.` and the box again. Nothing is kept of the try for a new network; one that was kept stays kept | `Controls.connect` |
| A kept network's wrong password that shows only as the wait running out | `Could not connect to <name>: check the password and try again.`, and the box stays | `Controls._join_kept` |
| NetworkManager does not say which networks it keeps | `NetworkManager does not answer.`, and nothing is joined | `Controls.connect` |
| **Wi-Fi settings…** cannot open `nmtui` | The card stays and says why | `shell/SettingsState.qml` |
| The network went out of range | `<name> is not in range any more.` | `Controls.connect` |
| A network that signs in with a name and a password | `This network signs in with a name and a password: use the Wi-Fi settings.` | `shell/SettingsCard.qml` |
| A switch on the computer holds a radio off | `Switched off by a key or switch on the computer.`, and the switch does not move | `controls.py`, `shell/SettingsCard.qml` |
| A part is not there (no Wi-Fi adapter, no sound card, no backlight) | One sentence in its place, or no row | `Controls.read` |
| Another file says otherwise about the lid | `Another file in /etc/systemd/logind.conf.d says otherwise.` | `Controls._set_lid` |

See [quick settings](../architecture/quick-settings.md) for how it works and what it keeps.

## 42. A fault of Bombadil's own

**The person wants** what broke to be mended, without finding out what broke or typing a command.

```mermaid
sequenceDiagram
    actor U as person
    participant B as the bar
    participant A as agentd
    participant C as the agent
    participant F as bombadil-fixes
    A-->>B: notice: Mail hit a problem of its own. Want me to fix it?
    U->>B: Fix it
    B->>A: notice_action
    A->>C: a turn, asked by repair
    C->>F: bombadil fix start, check, apply
    F-->>A: what became of it
    A-->>B: The fix is in. Try it again. with Undo
    C->>A: fix offer: send
    A-->>B: A fix is ready to send to the project. with Show it
    U->>B: Show it, then Send
```

1. A part that failed says so once on the line, in words of its own, with `Fix it` and `Not now`. Today mail does, when Thunderbird cannot be set up for an account or an account stops working (2026-12-27); for anything else the person asks in words: `adding my email failed, fix it`.
2. `Fix it` starts an ordinary turn: the line says `Reading what failed`, `Getting Bombadil's source`, `Testing the fix` and `Putting the fix in`, and Stop works.
3. The line reads `The fix is in: <what changed>. Try it again.` with `Undo`. A change to what shows, checks or sends (the bar, the apps, the command line, what mail sends) waits for `Show it` and then `Use it` instead. What changed restarts, and is put back if it does not come up.
4. When the agent offers the change to the project, the line reads `A fix is ready to send to the project: <what changed>`. `Show it` opens the exact change, and only once it has opened is there a press: `Send` opens a pull request (signed in to GitHub with `gh`), or `Open report` opens the project's new-issue page for the person to submit. The button does what it says, and names any earlier fix that goes with this one (`With it: <what changed>.`).
5. `Not now` on either offer, or closing the line with its ×, stays said until the agent offers again. A fix that was undone, or that did not work here, is no longer offered, and its line comes down.

### Where it breaks and what the person sees

| What goes wrong | What the person sees | Code |
|---|---|---|
| The restarted service does not come up | `The fix did not work (...), so it was taken out: <title>` | `bin/bombadil-fixes` (`guard`, `watch`) |
| The file that `Show it` opens does not open | `It did not open. Press Show it to try again.`, with no button that acts | `src/bombadil/fix_lines.py` |
| An update changed the same file | `An update set your fix aside: <title>`, with `Redo it` | `bombadil-fixes reapply`, `fix_lines.py` |
| The change needs a new file, or a file only an update changes | The agent says it arrives with an update, and offers to send it | `bin/bombadil-fixes` (`tier`), `src/bombadil/fixes.py` (`apply`) |
| Tests that passed before fail after | Nothing goes in; the agent says which | `src/bombadil/fixes.py` (`check`) |
| The change to send holds a name, an address or a key, or a binary file | Nothing is offered to send; the agent says what to take out | `src/bombadil/fixes.py` (`send`) |

See [self-fix](../architecture/self-fix.md) for the door, the lists and the files.
