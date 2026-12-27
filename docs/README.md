# Bombadil docs

Everything about how Bombadil is designed, how it is built and how to build on it, next to its code. The documents describe the product, not the people who work on it. If you have just cloned the repository, read the first section in order and then jump to what you want to do.

## Start here

1. [The README](../README.md): what Bombadil is, the parts in one table, how to try it.
2. [The principles](principles.md): the rules the design keeps, with a checklist for any change. They decide most questions before you ask them.
3. [The architecture](ARCHITECTURE.md): the parts, the path of one turn, where the code lives.
4. [The development guide](contributing/development.md): run it from a checkout, run the tests, and what each layer of testing proves.
5. [Making it yours](forking.md): what carries Bombadil's identity, what to keep in a fork, and recipes for the common changes.

[CONTRIBUTING.md](../CONTRIBUTING.md) is the short version for a pull request, and [AGENTS.md](../AGENTS.md) is the same for an AI coding agent.

## I want to put Bombadil on a computer, or update it

- [Installing Bombadil](INSTALL.md): the download and how to check it (checksums and the owner's signature), writing the stick, the installer's questions, how an installed computer is updated and what it does when an update is refused, the refresh that keeps the home folder, the Windows laptop VM, and what to do when a step goes wrong.

## I want to understand a piece

| Piece | Status | Page |
|---|---|---|
| The session daemon, the queue, providers | Shipped | [agentd](architecture/agentd.md) |
| The OS as tools for the agent | Shipped | [os-mcp](architecture/os-mcp.md) |
| The pill, the line, the welcome and the name card, the stone, chips, wallpaper, the notification server | Partly shipped | [shell](architecture/shell.md) |
| A right-click, copying words, and keeping a copy after its window closes | Shipped | [right-click and copy](architecture/copy-and-paste.md) |
| Cards in rails and strips (Now, Watching, Needs you, Machine, Away, Tips), dragging them, jobs, and Your desk: what the person keeps, shows when needed or puts away | Partly shipped | [desk](architecture/desk.md) |
| The panel that shows past asks and whole answers: Read, `chat`, Copy, Reply and what a turn did | Partly shipped | [the reading panel](architecture/reading-panel.md) |
| Apps the agent writes, the kit and its skill | Partly shipped | [app kit](architecture/app-kit.md) |
| The browser panel and signing in | Partly shipped | [browser and sign-in](architecture/browser-and-signin.md) |
| The machine's hands in the browser: it clicks and types while the person watches, moving the mouse takes over, and a button that reaches other people waits for the person | Partly shipped | [browser hands](architecture/browser-hands.md), contract [CONNECT.md](CONNECT.md#the-browser-hands) |
| Diagrams and reasons above the pill | Partly shipped | [cards and pictures](architecture/cards-and-pictures.md) |
| Undo | Partly shipped | [restore points](architecture/restore-points.md), [undo for your own files](architecture/home-undo.md) |
| A start that fails goes back by itself, and the disk's recovery key on a card | Shipped | [a start that fails](architecture/recovery.md) |
| The image, the installer, boot | Shipped | [ISO and install](architecture/iso-and-install.md) |
| How Bombadil's updates are signed and reach an installed computer: the key, the testing and stable channels, and the install image's release | Partly shipped | [releases](architecture/releases.md) |
| What keeps the session alive | Partly shipped | [session services](architecture/session-services.md) |
| The index that writes itself | Partly shipped | [brain](architecture/brain.md), contract [BRAIN.md](BRAIN.md) |
| One image on a computer nobody has seen, with or without NVIDIA: drivers, safe graphics, the laptop's keys, lid and power button, the lock screen, idle and sleep, and "this computer" | Partly shipped | [hardware](architecture/hardware.md) |
| The quick settings behind the clock: sound, Wi-Fi, Bluetooth, the screens, power, the lid and sleep, with no model | Shipped | [quick settings](architecture/quick-settings.md) |
| "update": Arch's packages and Bombadil's in one turn with a restore point, a line that counts, Undo and [Restart and go back], Arch's notes read first, and a quiet look that counts what waits | Shipped | [updates](architecture/updates.md) |
| Named coding sessions and the dots above the pill | Partly shipped | [coding sessions](architecture/coding-sessions.md) |
| A name, three voices, and the lines said when the person arrives or leaves | Partly shipped | [voice](architecture/voice.md) |
| What a person can ask, one tip at a time, from a table the machine checks: the card on the desk, and the Tips app that plays each tip on a small copy of the screen | Shipped | [tips](architecture/tips.md), contracts [TIPS.md](TIPS.md) and [TIP-SCENES.md](TIP-SCENES.md) |
| "Tell me when it's done", "tell me whenever", "every night, do this", and the one list of what runs on its own | Shipped | [autopilot](architecture/autopilot.md) |
| What it knows about you (see it, keep it, forget it) and what it is holding | Shipped | [memory](architecture/memory.md) |
| Noticing repeated asks, and checking itself: the "noticed" chip, the words and apps made from a repeat, the probes and the report the person sends | Partly shipped | [loop](architecture/loop.md), contract [LOOP.md](LOOP.md) |
| A fault of Bombadil's own fixed on request: the source, its tests, the door a fix goes in by, what it may not touch, and the change sent to the project on the person's press | Partly shipped | [self-fix](architecture/self-fix.md) |
| Mail in its own window, with Thunderbird as the unseen engine | Partly shipped | [mail](architecture/mail.md), contract [MAIL.md](MAIL.md) |
| Slack and the work tools (Notion, Linear, Jira, Todoist, ClickUp) as one line and one card, a reply or a ticket that leaves only on the person's press, and a service of its own that keeps the keys | Shipped | [connect](architecture/connect.md), contract [CONNECT.md](CONNECT.md) |
| The day, from the word `today`: the person's meetings and what is due as one card with a Join button, from calendars connected by their private link and kept as a copy on the machine, and one line before each meeting with Join and Brief me | Partly shipped | [today and the calendar](architecture/calendar.md), contract [CALENDAR.md](CALENDAR.md) |
| Saying an ask instead of typing it: hold Super+Space or press the mic | Shipped | [talk](architecture/talk.md), [push to talk](design/push-to-talk.md) |
| A line that starts with `note:` kept in a plain file with no model: the meeting's, or today's | Shipped | [notes](architecture/notes.md) |
| What is running, and closing it: the × on windows, the close words and the card | Partly shipped | [running](architecture/running.md) |
| What you can type: every word on one card, from a `?` on the pill | Shipped | [what you can type](architecture/commands.md) |
| Letters, budgets and PDFs written and changed on the machine, a changed copy beside the original | Partly shipped | [documents](architecture/documents.md) |
| Printing and scanning as jobs that count pages, scans with the words in them, set up on first need | Partly shipped | [printing](architecture/printing.md) |
| When the AI's plan runs out | Partly shipped | [poor man switch](architecture/poor-man-switch.md) |
| Bombadil installed on a disk, encrypted or plain: the guided, planned and whole-disk install, the refresh that keeps the home folder, the GRUB screen and remote control, and Bombadil as a pacman package that an installed machine updates with `pacman -Syu` (what it owns, the migrate and homefix steps, the config split, versions), and [updates as a turn](architecture/updates.md); the install card is designed | Partly shipped | [installed OS](architecture/installed-os.md) |
| What the desktop costs when nothing is happening, and the watch that keeps it low | Shipped | [idle cost](architecture/idle-cost.md), contract [IDLE-COST.md](IDLE-COST.md) |

A row that names a contract has a flat page in `docs/` that holds the exact wire formats, states and rules, because comments in the code point to it; the architecture page of the piece says how it works.

## I want to know how it should look and feel

- [The interaction model](ux/README.md): the surfaces, the stone's states, one conversation, and a gallery of screens.
- [Flows](ux/flows.md): first boot, sign-in, a turn, undo, building an app, coding sessions, the Away card, a message and its reply, connecting a service, keeping a widget on the desk, the day and joining a call, connecting a calendar, a promise, a watcher and a routine, from a repeated ask to a word, the machine working in the browser and the person taking it over, locking and closing the lid, "this computer", headphones, a screen that stays black, a start that does not work, the recovery key, and what the person sees when something fails.
- [Keys, timings and limits](ux/keys-and-timings.md): every key, duration and limit, with where it is defined.
- [The design system](design-system/README.md): colour, type, shape, motion, icons and the tokens that carry them.
- [Brand assets](brand/README.md): the mark and its files.
- [Design briefs](design/README.md): the reasoning behind each piece, written before it was built, each with a drawn page of mock-ups.

## I want to know what was decided and what is next

- [The decision log](decisions/README.md): every decision the briefs record, with its reason, its status and where it is built.
- [The roadmap](roadmap.md): what is shipped, in progress and designed.
- [Known issues](known-issues.md): defects that are still true.
- [History](history.md): how the project got here, in order.
- [The glossary](glossary.md): the project's own words.

## I want to look something up or check my work

- [Reference](reference.md): every command, environment variable, file, socket, unit and configuration key, with the page that owns it.
- [The security model](security-model.md): what the agent can do, who can reach what, and what undo covers and does not.
- [Documenting your piece](contributing/documenting.md): where things go, the shape of a page, diagrams, what must never be committed, and the checker.
- [Writing a design brief](contributing/design-briefs.md).
- [Testing the whole system in a VM](contributing/vm-testing.md): the smoke test that boots the real image, its modes (live, install, refresh, update, recover), what it covers and its traps.
- [The Mail contract](MAIL.md), [the brain contract](BRAIN.md), [the Tips contract](TIPS.md), [the tip scenes contract](TIP-SCENES.md), [the messages and connections contract](CONNECT.md), [the calendar contract](CALENDAR.md), [the loop's contract](LOOP.md) with its pages in `docs/loop/`, [Motion, and reduced motion](MOTION.md) and [what the desktop costs when nothing is happening](IDLE-COST.md): the exact wire formats, states and rules that comments in the code point to. The pages for [Mail](architecture/mail.md), [the brain](architecture/brain.md), [Tips](architecture/tips.md), [messages and connections](architecture/connect.md), [the browser hands](architecture/browser-hands.md), [today and the calendar](architecture/calendar.md), [the loop](architecture/loop.md) and [idle cost](architecture/idle-cost.md) say how each piece works; these say what it promises.
- `docs/screens/` and `docs/mail/screens/`: the screenshots the pages show. `docs/tools/check_docs.py`: the docs checker (`python3 docs/tools/check_docs.py --mermaid`).
