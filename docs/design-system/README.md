# Design system

> **Status:** Partly shipped
> **Code:** `share/qml/Bombadil/Theme.qml`, `share/qml/Bombadil/Style/`, `share/qml/Bombadil/icons/`, `shell/DeskTheme.js`, `share/qml/Bombadil/Stone.qml`, `share/qml/Bombadil/TipScene.qml`, `shell/PillState.qml`, `shell/AiCard.qml`, `shell/WidgetsCard.qml`, `shell/LineButton.qml`, `shell/NoticeChips.qml`, `shell/NoticedChip.qml`, `shell/NoticedCard.qml`, `shell/TipsCard.qml`, `shell/DevState.qml`, `shell/SessionChips.qml`, `shell/SessionPeek.qml`, `shell/CardHost.qml`, `shell/CardBox.qml`, `shell/CardButton.qml`, `shell/CardScroll.qml`, `shell/ScrollThumb.qml`, `shell/DraftBar.qml`, `shell/MessageFace.qml`, `shell/TaskFace.qml`, `shell/ListFace.qml`, `shell/RowsCard.qml`, `shell/Wallpaper.qml`, `scripts/make-wallpaper.py`, `scripts/console-palette.py`, `docs/brand/`
> **Design:** [The design system note](../design/design-system.md), [The Bombadil mark](../design/identity-brief.md), [Brand assets](../brand/README.md), [Boot and the wallpaper](../design/boot-and-wallpaper.md), [Bombadil's voice](../design/voice-brief.md), [Tips and desk defaults](../design/tips-and-desk-defaults-brief.md), [Messages and connections](../design/messages-and-connections.md)
> **Verified:** 2026-11-12 against `main` at `7d37bc5`, for what changed since `7d17600`, read in the code and the tests and not run: the stone's move into the kit (`share/qml/Bombadil/Stone.qml`, drawn by the pill and by `share/qml/Bombadil/TipScene.qml`), its properties `animate`, `ink`, `small`, `cueMs` and `remindMs`, the `needs` face's knock as a cue that ends and comes back, the stone paragraph, its table and the `needs` row, the recipe for a state of the stone, the Tips card (`shell/TipsCard.qml`) and the Tips scenes under reduced motion (`share/qml/Bombadil/TipScene.qml`, `tests/test_motion.py`), the test rows (`tests/test_stone_qml.py`, `tests/test_widgets_card_qml.py`, `tests/test_theme.py`, `tests/test_tips_card_qml.py`, `tests/test_tip_scene_qml.py`) and the gaps that name literals; also the statements on GRUB's password screen (`share/grub/bombadil/`, `grub_theme` in `packaging/bombadil/root/usr/bin/bombadil-install`, `packaging/bombadil/root/etc/grub.d/000_bombadil_screen`), on the voices (`src/bombadil/voice.py`, `share/voice/lines.toml`) and on the tabular figures of the Tips card (`shell/DeskCard.qml`, `shell/TipsCard.qml`). The counts in the test rows were taken by counting the tests in the files, not by running them; on 2026-11-13 the 33 of `tests/test_stone_qml.py`, the 35 of `tests/test_widgets_card_qml.py`, the 6 of `tests/test_sessions_qml.py`, the 14 of `tests/test_wallpaper.py` and the 8 of `tests/test_boot_console.py` were collected again with pytest and an empty module standing in for PySide6, which lists the cases and runs none of them. On 2026-11-13 these were read again at `7d37bc5`: the face table and the properties of `share/qml/Bombadil/Stone.qml`, the Tips card's literals in Known gaps against `shell/TipsCard.qml`, the faces `share/qml/Bombadil/TipScene.js` draws, and what the voices change, which is the greetings and the goodbye in `share/voice/lines.toml`; the history's empty line is in that file's shared `[empty]` table with no variant for a voice, and the page says so, where it had said that a voice changes it. Nothing was run. `share/qml/Bombadil/Theme.qml`, `share/qml/Bombadil/Style/`, `share/qml/Bombadil/icons/`, `shell/DeskTheme.js`, `shell/AiCard.qml`, `shell/WidgetsCard.qml` and `shell/Wallpaper.qml` are the same at `7d37bc5` as at `7d17600`. The file `shell/Stone.qml` in the earlier checks below is `share/qml/Bombadil/Stone.qml` at `7d37bc5`. The rest of the page was not read again. The checks before this one: 2026-11-09 against `main` at `ca7f80a` for what changed since the last check: the session chips, dots and peek and the line in the empty pill (`shell/DevState.qml`, `shell/SessionChips.qml`, `shell/SessionPeek.qml`, `shell/shell.qml`), the Away card and the Needs you rows (`shell/DeskState.qml`, `shell/RowsCard.qml`, `shell/DeskRail.qml`, `shell/DeskCard.qml`, `src/bombadil/away.py`, `src/bombadil/dev.py`), the width of a picture beside a window, and the tests that cover them (`tests/test_sessions_qml.py`, `tests/test_desk_qml.py`, `tests/desktop/driver.py`). The condition that lights the `needs` face (`Dev.attention`, `DeskState._refreshNeeds`), the tones the Away card takes (`DeskState._machineTone`) and where the dots sit (above the pill's left end, in `shell/shell.qml`) were read again in this pass. The rest of the page was read on 2026-11-08 at `7176e55`, and `share/qml/Bombadil/Theme.qml`, `share/qml/Bombadil/Style/`, `shell/Stone.qml`, `shell/PillState.qml`, `shell/AiCard.qml`, `shell/Wallpaper.qml`, `shell/DeskTheme.js` and the icons are the same at `ca7f80a`. Since then `Theme.qml`, `Style/` and `shell/Stone.qml` changed for reduced motion (`Theme.reducedMotion` and `Theme.duration`, the motion tokens reading 0 under it, `BusyIndicator`, `ProgressBar`, the stone's lean), and what this page says about reduced motion was added and checked against `main` at `f0485c2`; the rest of the page was not read again at that commit. The change since `f0485c2` was added and checked against `main` at `24c836c`: the section on the cards of connections, the readers it adds to `info`, `accentInk`, `warn`, `warnInk`, `bad`, `badInk`, `good`, `sunken`, `faint`, `raised`, `overlay` and `borderActive`, the row of the line's table about a card with a box, the test rows, the two rows of the words table and the gaps that name the new literals, read in `shell/CardHost.qml`, `shell/CardBox.qml`, `shell/CardButton.qml`, `shell/CardScroll.qml`, `shell/ScrollThumb.qml`, `shell/DraftBar.qml`, `shell/MessageFace.qml`, `shell/TaskFace.qml`, `shell/ListFace.qml`, `shell/PillState.qml`, `shell/shell.qml` and `src/bombadil/cards.py`, and the tests in `tests/test_connect_cards_qml.py` and those added to `tests/test_pill_qml.py` by their names and what they assert; no test was run. The rest of the page was not read again at that commit. The change from `24c836c` to `7d17600` (the Widgets card) was added and checked against the code at `7d17600` on 2026-11-11: the paragraph on the card, its line in the list of what is built, the rows of `glassLine`, `smallSize`, `captionSize`, `radiusLine`, `fast` and `normal` and the paragraph on reduced motion that name it, the test rows and the gap that names its literals, read in `shell/WidgetsCard.qml` and `shell/shell.qml` and in `tests/test_widgets_card_qml.py` by what it asserts; no test was run. The rest of the page was not read again. On 2026-12-25, with the day, promises and Autopilot, and the loop joined, these were read in the code and nothing was run: who reads `focusRing`, `borderActive`, `glassChip`, `glassCard`, `chipHeight` and `sunken`, the buttons, the chip and the card of Noticed (`shell/LineButton.qml`, `shell/NoticedChip.qml`, `shell/NoticedCard.qml`), a list that is a day and one in groups (`shell/ListFace.qml`), where `Tab` goes from the empty pill (`shell/shell.qml`), and how long a notice, a read warning and a line with its own Undo stay (`shell/PillState.qml`, `shell/StatusLine.qml`). The same day, with pull request 58 joined, the buttons and dots of the Away card (`src/bombadil/away.py`, `shell/DeskState.qml`) and the chip of what a turn kept (`shell/KeptChip.qml`) were read in the code. On 2026-12-25 what the page says about the chips of several tasks, their words and the flashed words of a finished task was read in `shell/QueueChips.qml`, `shell/PillState.qml` and `src/bombadil/agentd.py`; nothing was run.

Bombadil's look is one set of values kept in one file, `share/qml/Bombadil/Theme.qml`. The shell, the app kit, the `Bombadil.Style` controls, the wallpaper and every generated app read it, so a window the agent writes looks like the pill. This page is the token reference: the names and values, who reads them, how to add or change one, and which tests hold them. The reasoning behind the look is in [the design note](../design/design-system.md) and is not repeated here. This page documents `Theme.qml` and the code. Where the note says something else, the note is the design intent and [Known gaps](#known-gaps) lists each difference.

## What is built

- **Shipped:** the tokens, the `Bombadil.Style` controls, the 86 icons, the stone in the pill with its nine faces, the AI card that a click on the stone opens, the wallpaper under the desk, the boot console's palette and the logo files. Tests cover the tokens, the stone, the wallpaper, the console palette and the logo files; the style and the icons are checked by a gallery that is run by hand ([Tests](#tests)).
- **Shipped:** the coding sessions' chips, dots and peek in the bar, and the line in the empty pill that says a session waits ([Session chips, dots and the peek](#session-chips-dots-and-the-peek)); the desk's Away card and Needs you rows draw their dots in the tones of [Colour says who](#colour-says-who). `tests/test_sessions_qml.py` and `tests/test_desk_qml.py` cover them ([Tests](#tests)).
- **Shipped:** the Widgets card, which the word `widgets` opens above the pill in the AI card's shape ([The pill's states](#the-pills-states)). `tests/test_widgets_card_qml.py` covers it ([Tests](#tests)).
- **Shipped:** the chip beside the pill that says something was noticed, and its card ([The pill's states](#the-pills-states)). `tests/test_loop_qml.py` covers when they show and what they send, and not their colours.
- **Shipped:** the stone in the kit (`Kit.Stone`), which the pill and the Tips scenes both draw, and the Tips card on the desk, which reads the desk's values and `Kit.Theme` and holds no hex colour ([The mark and its states](#the-mark-and-its-states), [the Tips page](../architecture/tips.md#the-tips-card-on-the-desk)). `tests/test_stone_qml.py`, `tests/test_tips_card_qml.py` and `tests/test_tip_scene_qml.py` cover them ([Tests](#tests)).
- **Shipped:** the faces of the cards that come from the person's connections, with their box and their press button ([The cards of connections](#the-cards-of-connections)). `tests/test_connect_cards_qml.py` covers them ([Tests](#tests)).
- **Partly shipped:** voices for the interface's words. The Merry, Plain and Quiet voices are on `main` for the greetings and the goodbye (`share/voice/lines.toml`, `src/bombadil/voice.py`), and the person picks one on the name card. The history's empty line and the interface's other words are the same in every voice.
- **Partly shipped:** a still version of every animation under reduced motion. There is one switch, `Theme.reducedMotion`, set by the shell and by the app runtime from `BOMBADIL_REDUCE_MOTION=1`, and `fast`, `normal` and `slow` read 0 under it, so the stone, the wallpaper, the desk, the Tips scenes, the kit and an app's own animations have a still version ([Reduced motion](#reduced-motion)). Hyprland's window slides and fades have none.
- **Designed:** a `hairline` token (the 1 px border) and a `shadowPopup` token, which [the design note](../design/design-system.md) names. `Theme.qml` has neither.

The mark's design reasoning is in [the identity brief](../design/identity-brief.md) and its construction in [the brand assets page](../brand/README.md). The kit's component catalogue is in [the app kit doc](../architecture/app-kit.md). None of them is repeated here.

## How the tokens reach the screen

```mermaid
flowchart LR
    Theme["Theme.qml (singleton in module Bombadil)"]
    Style["Style/ controls (Bombadil.Style)"]
    Kit["kit components, Stone and TipScene among them"]
    Engine["appkit engine: style, font, import path"]
    Apps["apps run by bombadil-app"]
    Shell["shell/*.qml, Wallpaper.qml"]
    Desk["DeskTheme.js, then the desk"]
    Gen["make-wallpaper.py, console-palette.py"]
    Out["wallpaper PNG, boot entry and GRUB drop-in parameters"]
    Copies["share/hypr/bombadil.lua, GRUB theme, icons, brand SVGs"]
    Theme -->|"Theme.x"| Style
    Theme -->|"Theme.x"| Kit
    Style --> Apps
    Kit --> Apps
    Engine --> Apps
    Theme -->|"Kit.Theme.x"| Shell
    Theme -.->|"copied by hand, checked by test_theme.py"| Desk
    Theme -.->|"read by a pattern"| Gen
    Gen --> Out
    Theme -.->|"copied by hand, partly checked"| Copies
```

| Reader | How it gets the tokens |
|---|---|
| Kit components | They live in the module that holds `Theme.qml`, so they write `Theme.x` with no import. `Theme.qml` is `pragma Singleton`, registered as `singleton Theme 1.0 Theme.qml` in `share/qml/Bombadil/qmldir`. |
| `Bombadil.Style` controls | A module of their own: `share/qml/Bombadil/Style/qmldir` starts with `module Bombadil.Style`. Every file that reads a token does `import Bombadil` and then writes `Theme.x`. `Page.qml`, `EditMenu.qml` and `ScrollView.qml` read none (`ScrollView.qml` imports `Bombadil` and does not use it). |
| Generated apps | `import Bombadil`. `src/bombadil/appkit/engine.py` sets the style `Bombadil.Style` (`QT_QUICK_CONTROLS_STYLE` and `QQuickStyle.setStyle`), the application font to Inter at 14 px, and the import path to `share/qml` (this checkout first, then the installed copy), and `make_engine` writes `Theme.reducedMotion` from `BOMBADIL_REDUCE_MOTION=1` ([Reduced motion](#reduced-motion)). The app runtime also reads `Theme.bg` through `THEME_PROBE` to colour the native window (`src/bombadil/appkit/runtime.py`). |
| The shell | `import Bombadil as Kit`, then `Kit.Theme.x`. Quickshell resolves a singleton only from its own directory or from the import path, so `bin/bombadil-shell` exports `QML2_IMPORT_PATH=<root>/share/qml` and then runs `quickshell -p shell/shell.qml`. The image runs that wrapper as the `bombadil-shell` user unit (`packaging/bombadil/root/usr/lib/systemd/user/bombadil-shell.service`), which Hyprland's start hook restarts. `shell/Wallpaper.qml` reads `Kit.Theme.bg` and `Kit.Theme.slow` the same way. `shell/shell.qml` also writes `Kit.Theme.reducedMotion` from the environment with a `Binding`. |
| The desk's logic | `shell/DeskTheme.js`, a `.pragma library` script of plain values. A library script cannot import a directory, so it cannot read `Theme.qml`. The colours whose names differ from their token (`panel`, `strip`, `you`, `machine`, `sessions`, `ok`, `amber`, `amberText`, `red`, `redText`, `onAccent`) carry the token's name in a comment. `cardWidth` (`railWidth`) and `stripHeight` (`chipHeight`) differ too and carry none. The real link is `tests/test_theme.py`, which compares 25 of the file's 33 values. |
| The wallpaper picture and the boot console | Two scripts read `Theme.qml` with the pattern `readonly property color <name>: "#RRGGBB"`, which sees only opaque six-digit colours. `scripts/make-wallpaper.py` draws `share/wallpaper/bombadil.png` from `bg`, `sunken`, `panel`, `raised` and `border`, and takes the stone's outline from `docs/brand/bombadil-mark.svg`. `scripts/console-palette.py` prints the kernel's 16 console colours. Their output is committed, and a test fails when it goes stale ([Ground](#ground-wallpaper-and-boot-console)). |
| Files that are not QML | `share/hypr/bombadil.lua`, `share/grub/bombadil/theme.txt`, the installed icons and `docs/brand/*.svg` repeat some values as literals. [Changing a token](#changing-a-token) says which are checked. |

## Content fundamentals

The words of the interface are part of the look. The rules are in [the design note](../design/design-system.md#content-fundamentals), in the principle [one design language](../principles.md#one-design-language) and in [the voice brief](../design/voice-brief.md#the-rules), which adds the line limits and keeps `On it`, `Undo` and `Details` plain in every voice. What the code does about them:

- No test enforces the rules for the shell's own words. `tests/test_rest.py` checks the resting lines only: each is under 100 characters and has no em dash. A search of `shell/*.qml`, `src/bombadil/narrate.py`, `src/bombadil/rest.py`, `src/bombadil/finder.py`, `src/bombadil/notices.py`, `src/bombadil/dev.py` and `src/bombadil/away.py` for a string ending in `!` finds none.
- A turn that changed something keeps its line with `Undo` and `Details`; one that cannot be undone says `can’t be undone` in `badInk` (`shell/StatusLine.qml`).
- The agent is told, in its system prompt in `src/bombadil/providers.py`, to reply in one or two plain sentences with no markdown and no lists when it did something (up to four when something did not work or is left), and in full, with a few marks, when the person asks for something to read. Nothing checks the reply. The line above the pill shows one line while a turn runs and at most four when it ends (`maximumLineCount` in `shell/StatusLine.qml`), with the marks taken off; the rest is on the [reading panel](../architecture/reading-panel.md). The panel is two fifths of the screen, held between 400 and 520 px (`widthFor` in `shell/ConversationState.qml`); under 1100 px of screen it covers windows.
- The voices (Merry, Plain and Quiet) change the greetings and the goodbye, which `share/voice/lines.toml` holds, a set of tables for each voice, and the name card selects one (`src/bombadil/voice.py`, `shell/PersonaCard.qml`). The history's empty line is in the file's shared `[empty]` table, with no voice variants. It and the interface's other words are the same in every voice: fixed strings, such as the ones below, the step lines that `src/bombadil/narrate.py` writes and the resting lines in `src/bombadil/rest.py`.

| Moment | Words | Source |
|---|---|---|
| Prompt placeholder, connected | `Ask anything` | `shell/shell.qml` |
| Prompt placeholder while a coding session waits for you | `reviewer on Acme: run the migration?`, `api and reviewer are waiting` or `5 sessions are waiting`; a session that finished reads `<title> finished: <its last line>` and one that stopped `<title> stopped: <its last line>`. Each is followed by three spaces and `⇥`, and the line takes the place of `Ask anything` and of the resting hint, in `accentInk` | `Dev.line` in `src/bombadil/dev.py`, shown by `shell/shell.qml` |
| Prompt placeholder, before agentd's first answer | `Starting` | `shell/shell.qml` |
| Prompt placeholder, agentd missing | `Waiting for agentd…` | `shell/shell.qml` |
| A turn starts | `On it` | `shell/PillState.qml` |
| The chips of several asks | `also`, `done`, `run now`, and why an ask waits: `next`, `3 running`, `after the update`, `after “build me a photo tool”` | `shell/QueueChips.qml`; `_wait_reason` in `src/bombadil/agentd.py` |
| A turn is being stopped, was stopped, ended with nothing to say | `Stopping`, `Stopped.` (agentd's own line is `Stopped while installing ffmpeg.` when a step was running), `Done.` | `shell/PillState.qml`; `stopped_line` in `src/bombadil/narrate.py` |
| Typing while disconnected | `Not connected to the agent yet.` | `shell/PillState.qml` |
| The socket drops during a turn | `Lost touch with the agent. Reconnecting.` | `shell/PillState.qml` |
| The AI is out of plan, or paused by hand | `Claude is at its limit until 15:00. Your apps and files still work.`, `Claude is paused. Your apps and files still work.` | `words` in `src/bombadil/rest.py` |
| The empty field while the AI rests | `Open or find anything. Asks wait for 15:00.` | `words` in `src/bombadil/rest.py`, set as the placeholder by `shell/shell.qml` |
| A turn the limit stopped halfway | `Claude hit its limit partway, after changing 2 files. It carries on at 15:00.` | `cut_off` in `src/bombadil/rest.py` |
| An ask kept while the AI rests | `Kept for 15:00. Found on this computer:` | `kept` in `src/bombadil/rest.py` |
| The AI comes back | `Claude is back. Running your 3 waiting asks.` | `back` in `src/bombadil/rest.py` |
| What a hovered session dot says of the session | `Claude · working`, `· ready`, `· waiting for you`, `· finished`, `· stopped` or `· asleep`, then ` · yours` or ` · own copy` | `DevState.stateWords` in `shell/DevState.qml` |
| The Away card | `While you were away`, `since 09:05 · a click puts this away`, `and 2 more`, `Nothing happened`, the buttons `Open`, `Why?` and `Undo`, and on its strip `back · 3 things` (`back · 1 thing`, `back · nothing new`) | `src/bombadil/away.py`, `shell/DeskState.qml` |
| The Tips card | `Tips`, a tip's one line, a button that reads the words to type, and `All tips ›` | `share/tips/tips.toml`, `shell/TipsCard.qml` |
| The button of a draft on a card | `Send` for a Slack reply, `Create` or `Comment` for a task, and `Copy and open` on the card of a notification, which sends nothing. Beside a lit send button: `Yours: Send` (`Yours: Create`, `Yours: Comment`) | `BUTTONS` in `src/bombadil/cards.py`, `shell/DraftBar.qml` |
| What a card says of its draft after the press | `Sending…` while it goes, the receipt (`Posted in #launch · 11:04`) with `Open in Slack`, and after a press that may have gone `I can't tell whether that went. Look in Slack before you press again.` with the tick `I looked in Slack` | `SENDING_LINE` and `UNKNOWN_LINE` in `src/bombadil/cards.py`, `shell/DraftBar.qml`, the receipt in `src/bombadil/connect/slack.py` |
| The last hot reload of an app failed; the previous window stays up | `Reload failed` | `share/qml/Bombadil/AppWindow.qml` |
| An app cannot load at all | `<title> could not load`, then `Fix the file and it reloads by itself.` | `src/bombadil/appkit/runtime.py` |

## Colour

Every value below is read from `Theme.qml`. In QML a colour with alpha is `#AARRGGBB`; CSS's `#RRGGBBAA` form is the same colour, and the CSS column of the glass table is computed that way (`docs/design/pages/bombadil-mark.html` writes the pill's glass as `rgba(26, 29, 33, .94)`). Contrast ratios were computed from these hex values against the opaque colour.

### Colour says who

White is the person, orange is the machine acting, blue is a coding session. This is the principle [colour says who](../principles.md#colour-says-who). The desk's dots, edges, meters and strips follow it. The dots above the pill that stand for coding sessions follow it in part: they are coloured by state and never blue ([below](#session-chips-dots-and-the-peek)).

| Colour | Means | Token |
|---|---|---|
| white | you | `fg` (`DeskTheme.you`) |
| orange | the machine while it acts | `accent` (`DeskTheme.machine`) |
| blue | a coding session on the desk's rows, and neutral facts | `info` (`DeskTheme.sessions`) |
| amber | a step that touches the system, or something waiting on you | `warn` |
| red | failed, offline, or cannot be undone | `bad` |
| green | connected and healthy | `good` |

- A status has a mark (a dot, an edge, an icon) and, where it carries text on the dark ground, an ink: `accentInk`, `warnInk`, `badInk`. Coloured text uses the ink, never the mark: `bad` as text on `panel` is 4.1:1, `badInk` is 8.2:1. The shell follows this rule with one exception, the percent of a crossed line on the Machine card, which `shell/RowsCard.qml` draws in the mark (`amber` or `red`). The kit does not follow it in several places ([known gaps](#known-gaps)).
- Hue is not the only signal in the shell: the stone's faces differ by shape and motion as well as colour, and `shell/StatusLine.qml` shows the exact command beside an amber or red edge, and each state of a list card's row has a shape as well as a colour ([The cards of connections](#the-cards-of-connections)). Elsewhere `good` and `bad` differ by colour, with the words beside them to say which: the desk's dots (`toneColor` in `shell/RowsCard.qml`) and the kit's `Badge` and `Meter` tones.
- The AI resting is nobody's colour: its stone is grey and hollow (`muted`), never `warn`, `bad` or `accent`, and its line is a plain step line that is never red (`shell/StatusLine.qml`). The resting setup state is not one of the states that give the face `needs` (`PillState.face`).
- The Machine card ([the desk page](../architecture/desk.md)) follows the same rule: a stack row cuts its track into the three who-colours (`machine`, `sessions`, `you`) by who holds the memory, and a line that is crossed turns the row's tone `amber`, or `red` for a full disk (`PARTS` and `DISK_RED` in `src/bombadil/vitals.py`; the tones in `toneColor` in `shell/RowsCard.qml`).
- The Away card ([the desk page](../architecture/desk.md#the-away-card)) tells its rows apart by the colour of the dot, with the words beside it. The tones are fixed in `TONES` in `src/bombadil/away.py`; `DeskState` knows six tones in all, the Machine card's, and reads an unknown one as `you`. A failed turn, job or session is `red` (`bad`), a session that waits is `sessions` (`info`, the sessions' blue), what finished is `ok` (`good`), what changed is `machine` (`accent`), and the plain rows `and N more` and `Nothing happened`, which have no dot, are `you` (`fg`). The card is 300 px wide (`railWidth`), its dots are 9 px on rows of 44 px (`rowHeight`), its title is `While you were away` and its buttons, `Open`, `Why?` and `Undo` (on a routine's run that changed the system), are 22 px high. `away.py` sends at most four rows and one counting row, and `DeskState` keeps six (`awayMaxRows`). The Needs you card draws each waiting session as a `sessions` dot with a ring that pulses while the session asked something.
- The coding sessions' dots above the pill are not blue. `DevState.color` gives each one of five colours by state: `accent` while it works, `accentInk` when it is the person's turn, `bad` when it failed, `borderActive` when it sleeps and `muted` otherwise. No file that draws the dots reads `info`; the blue reaches the screen through the desk's rows and as the ring that marks an `active` row of a list card (`shell/ListFace.qml`). The state is also told without colour: a working dot pulses, a lit one has a halo, a session the person started by hand is a ring, and the peek says it in words ([Session chips, dots and the peek](#session-chips-dots-and-the-peek)).
- A card or strip that the person drags is the person's hand. Over a rail, the mark that shows where it would land is a line across the column in `you` (`DeskTheme.you`, the same white as `fg`; `shell/DeskRail.qml`). It is 3 px high and has no token ([known gaps](#known-gaps)).
- In the pill, the stone, the border and Stop use `accent` for the machine's turn, and the desk's `machine` colour is the same orange; a working session's dot is `accent` too. `accent` also marks what is chosen or primary: the border of a shown app chip, of big and primary setup chips and of a primary notice chip in the shell, `run now` on a waiting queue chip, the one button a row of the Noticed card asks with (`shell/LineButton.qml`), the AI card's switch when it is on, the ring of the button that sends on a card of the person's connections and the edge of a primary button on one (`shell/CardButton.qml`), and in the kit the primary button (`highlighted: true`), a checked box or switch, the focus ring, text selection, links and the selected-tab underline. One primary button per view.

### Surfaces

| Token | Value | For |
|---|---|---|
| `bg` | `#101214` | Window background (`ApplicationWindow`, `AppWindow`, the app runtime's native window) and the desktop ground: the wallpaper window and the layer that dims a picture of the user's own (`shell/Wallpaper.qml`), `background_color` in `share/hypr/bombadil.lua`, the ground of GRUB's password screen (`share/grub/bombadil/background.png`, which the installer copies to the disk, and `desktop-color` in `share/grub/bombadil/theme.txt`, a file nothing installs), colour 0 of the boot console. |
| `panel` | `#1a1d21` | Cards and panels (`Pane`, `Dialog`, `Drawer`), the tile behind the mark. The shell's surfaces are its glass variants. |
| `raised` | `#22262b` | Hover on kit rows (`ListRow`, `DataTable`), the selected row of a style `ItemDelegate`, inputs, default buttons, the line's Undo and Details and a plain button on the Noticed card, a meter's track on a desk card, and on a card of the person's connections the face of a button and a list row under the pointer. |
| `overlay` | `#2a2f36` | Popups, menus, tooltips, toasts, chart tooltips, a default button's hover, a hovered notice chip, a hovered button on a card of connections. The same value as `border`. |
| `sunken` | `#0c0e10` | Editors, code, wells, the box a card's reply or field is written in, and the answer to a press on the Noticed card. Also the ink of the popup shadow and of the modal backdrop, and where the wallpaper's corners fall to. |
| `border` | `#2a2f36` | Hairlines between surfaces, the pill's resting border, Hyprland's inactive window border, the hover fill of a chip or a line button. |
| `borderStrong` | `#3a414a` | The outline of a control and of a floating surface, a hovered outline, menu separators, a switch's off track (the kit's and the AI card's), the pressed fill of a chip or a line button, the border of a session's project chip while one of its sessions waits. |
| `borderActive` | `#4a525c` | The dot of a coding session that sleeps (at 70% opacity), and the outline of whatever holds the keyboard: the pill's border while it holds it, and in the built-in mail app (`share/apps/mail`) a focused field (`QuietInput.qml`, `QuietArea.qml`) and the row the keyboard is on (`MailRow.qml`), and on a card of connections the box that holds the keyboard, the button it is on and the list row it is on; and in the bar the name card's field, and the chip or the × of a notice that has the keyboard. |

### Glass

The shell's surfaces float over windows: `panel` at a set opacity. Apps are opaque and use `bg` and `panel`.

| Token | QML value | CSS | Opacity | For |
|---|---|---|---|---|
| `glassPill` | `#f01a1d21` | `#1a1d21f0` | 94% | The prompt bar; the default `ground` of the stone; the peek over a session's dot. |
| `glassLine` | `#e61a1d21` | `#1a1d21e6` | 90% | The line above the pill, the picture above it, the AI card and the Widgets card (`StatusLine`, `CardHost`, `AiCard`, `WidgetsCard`). |
| `glassChip` | `#d91a1d21` | `#1a1d21d9` | 85% | Queue chips (running beside, finished and waiting asks), running-app chips, quiet setup chips, found chips, quiet notice chips, a project's chip of coding sessions and the chip that folds them, the `noticed` chip, the chip of what a turn kept. |
| `glassCard` | `#f51a1d21` | `#1a1d21f5` | 96% | The desk's cards, through `DeskTheme.panel`, the Noticed card and the recovery key's card. |
| `glassStrip` | `#f21a1d21` | `#1a1d21f2` | 95% | The desk's strips, through `DeskTheme.strip`. |
| `glassRaised` | `#f022262b` | `#22262bf0` | 94% of `raised` | A chosen chip: the app chip whose window is shown, big and primary setup chips, a primary notice chip. |

### Ink

| Token | Value | For | On `panel` |
|---|---|---|---|
| `fg` | `#e6e8eb` | Primary text, and the mark's ink on the dark ground. | 13.8:1 |
| `muted` | `#8b939c` | Secondary text, captions, the clock, placeholders in the pill, the stopped and the resting stone, a project chip's name and the peek's lines, the dot of an idle session. | 5.4:1 (4.3:1 on `overlay`) |
| `faint` | `#5c636b` | Disabled text, the Tab ghost, the label of a queue chip (`also`, `done`, `next`, why an ask waits, or the time, `limit` or `paused` while the AI rests), placeholders in kit fields, the placeholder of a card's box and the dash of a list row that is `gone`. | 2.8:1 |

`faint` is not for essential text. `Diagram` draws a box's optional `note` and its `drawing…` label in `faint` ([known gaps](#known-gaps)).

### Accent and status tones

| Token | Value | For |
|---|---|---|
| `accent` | `#d97757` | The machine acting: the working stone, the pill's border while a turn runs, a working session's dot, the focused window's border, the primary button, the focus ring. The mark is never a still orange logo: the stone is orange only while it rolls in the pill (`share/qml/Bombadil/Stone.qml`), or in a Tips scene's drawing of the pill. Drawn as a logo, tile or icon it is ink, with `accent` only on the dot of the i in the lockup. |
| `accentHover` | `#e38a6c` | Hover of an accent fill. |
| `accentPressed` | `#c4633f` | Pressed state of an accent fill. |
| `accentFg` | `#ffffff` | Text and icons on an accent fill: 3.1:1, so 14 px medium or larger. |
| `accentSoft` | `#33d97757` | A tinted wash behind accent things: a selected kit row (`ListRow`, `DataTable`), a checked button, a slider handle's halo, Stop's hover. |
| `accentInk` | `#f2c4b3` | Text in the accent family on the dark ground: the word `Stop` and the empty pill's line while a coding session waits, and the label `Yours: Send` beside a card's lit button. The dot of a session whose turn it is, with its halo. 10.7:1 on `panel` as text. |
| `accentOnLight` | `#b4532f` | The accent on a light page (print, the lockup on white). 4.48:1 on `groundLight`; `accent` there is 2.8:1. |
| `good` | `#5fb36b` | Connected, at rest, done, the tick before a receipt on a card and the mark of an `ok` row. Meant as a mark; the kit also draws text in it ([known gaps](#known-gaps)). |
| `warn` | `#e0a93b` | A step that touches the system (the line's amber edge), a stone waiting on you, a line crossed on the Machine card, and on a card of connections the wash and border of its warnings and the triangle of a row that warns. |
| `warnInk` | `#e8c38d` | The exact command under a marked step, the words of a card's warnings and the line that says a press may have gone. 10.2:1 on `panel`. |
| `bad` | `#d05555` | Failed, offline, irreversible: edges (a warning notice's too), the offline outline, destructive buttons, the dot of a session that failed, the cross of a `bad` row on a list card. A mark, not text (4.1:1). |
| `badInk` | `#f0a0a0` | Error text and `can’t be undone` in the shell, the words of a warning notice, and the line under a card's button when a press was refused. |
| `badLine` | `#7a2e2e` | The pill's border when the agent is unreachable. |
| `info` | `#5b9bd5` | Coding sessions on the desk's rows (as `DeskTheme.sessions`: Needs you, Away, the Machine card's stack) and neutral facts, among them the ring of an `active` row on a list card. The dots above the pill do not use it. |

`Theme.tone(name)` maps the six tone names used across the kit (`accent`, `good`, `warn`, `bad`, `info`, `muted`) to these colours and falls back to `fg`.

### Charts

`series` holds eight colours in a fixed order: `#3987e5`, `#d95926`, `#199e70`, `#c98500`, `#d55181`, `#008300`, `#9085e9`, `#e66767`. Series 1 is `series[0]`. Use them in order. `LineChart` and `StackedBar` fall back to `muted` after the eighth instead of cycling. `grid` is `#262a30` (gridlines) and `axis` is `#383e46` (the baseline).

## The mark and its states

The mark is a stone with a lowercase b cut through it. [The brand assets page](../brand/README.md) holds its construction and [the identity brief](../design/identity-brief.md) the reasoning. The rules that touch tokens:

- The mark is ink: `fg` on the dark ground, `inkOnLight` on a light page, black or white in print. The stone takes a colour only in the pill and in the Tips app's drawing of it, and only its state's colour; on the Tips card's picture it is `fg`, because a poster belongs to nobody. The one fixed touch of orange is the stone that dots the i in the lockup (`accent` there, `accentOnLight` on the light lockup).
- Never draw the mark as a still orange logo, and never on an orange or red tile: `accent` is the colour of Claude's logo and Bombadil also runs Codex.
- No face, no mascot, no Tolkien imagery, no logo wallpaper, no boot splash. The principle is [original](../principles.md#original). The wallpaper carries the stone very faintly, drawn from surface tokens with no orange ([Ground](#ground-wallpaper-and-boot-console)).

`share/qml/Bombadil/Stone.qml` (`Kit.Stone`) draws it in the pill and in the Tips scenes: a 24 by 24 item with the stone 18 px wide and the b stroked 1.6 px wide in `ground`, so it reads as a cut. It is in the kit because those two draw it, and it is internal: it is not in the apps skill, and `bombadil-app check` refuses it in an app the agent writes ([Internal components](../architecture/app-kit.md#internal-components)). The b is not transparent: the stone must sit on a flat colour equal to `ground`. Where the mark sits on a picture, outside Qt, use `docs/brand/bombadil-mark.svg`, whose b is a transparent hole. The stone rolls about its centroid while the b stays level, and in a knock or a lean the b slides with the stone's centre but never tilts.

| Property | Type | Default | Meaning |
|---|---|---|---|
| `face` | string | `rest` | One of the nine faces below. |
| `ground` | colour | `glassPill` | The colour the b is cut in. |
| `reducedMotion` | bool | `false` | Working pulses instead of rolling, `needs` holds its glow, `done` fades in, the lean is instant. `shell/shell.qml` binds it to `Kit.Theme.reducedMotion`. |
| `settle` | int, ms | 400 | For this long after the stone is created it is painted `good` whatever its face says, then follows its face. With `animate` off there is no wait. |
| `animate` | bool | `true` | `false` paints the face in its colour at once, skips the settle timer and runs no animation. The pose (`turn`, `knock`, `lean`, `hopY`, `hopSx`, `hopSy`, `glowOpacity`) is plain values for whoever draws the stone, which is how a Tips scene draws it a frame at a time. It wins over `reducedMotion`. |
| `ink` | var | `""` | `""` or `false` keeps the state colours. `"fg"` or `true` draws the stone and all its marks (glow, square, outline, dashes) in `fg`, `"muted"` in `muted`: no green, orange, amber or red. The faces still differ by shape and motion. |
| `small` | bool | `false` | The identity brief's 16 px drawing: the stone full bleed and the b cut as the brand's own 1.5 px outline, the path of `bombadil-symbolic.svg`. |
| `cueMs` | int, ms | 9600 | How long the `needs` knock plays when the face starts to need you: six beats of 1.6 s. |
| `remindMs` | int, ms | 300000 | After the cue, how often one beat of 1.6 s plays again while the face is still `needs`. |

The `settle` delay is a workaround. The code records that the scene graph dropped a colour change made in the first frames after the bar started: the face went `starting`, then `rest` 39 ms later, and the stone stayed orange. It gives no cause. A `starting` face therefore shows green for its first 400 ms and then turns orange if it is still starting. The faces that are not the filled stone (`stopped`, `resting`, `offline`) are drawn in their own colour from the first frame. With `animate: false` there is no first frame to lose, and the stone is painted in its face's colour at once.

### The pill's states

```mermaid
stateDiagram-v2
    [*] --> starting : bar starts
    starting --> rest : agentd answers
    starting --> offline : no answer in 15 s
    rest --> listening : pill holds the keyboard
    listening --> rest : keyboard given back
    rest --> working : Enter
    working --> done : turn ends
    working --> stopped : Esc or Stop
    working --> rest : turn ends in an error
    done --> rest : line fades or is put away
    stopped --> rest : line fades
    rest --> needs : setup or a session waits on you
    working --> needs : a session waits on you
    needs --> rest : answered
    rest --> resting : the AI is out of plan or paused
    working --> resting : the limit stops a turn
    resting --> rest : the AI is back
    rest --> offline : agentd lost
    working --> offline : agentd lost
    offline --> rest : agentd back
```

`offline` can follow any state, because `!connected` is the first test in `PillState.face`. `needs` outranks `working`, so a turn that is running shows `needs` while a session waits, and `working` again when none does. `resting` is shown only while no turn runs and nothing waits on the person: `offline`, `needs` and `working` outrank it, and it outranks `done` and `stopped` (`tests/test_rest_qml.py`).

| `face` | Stone | Motion | Under reduced motion | `PillState.face` gives it when |
|---|---|---|---|---|
| `starting` | `accent`, rolling | As `working`; the pill also says "Starting". | Pulse. | Not connected, agentd has never answered, and the 15 s `booting` timer in `shell/shell.qml` is still running. |
| `rest` | `good`, still | None. | Same. | Otherwise, including a closing line that ended in an error. |
| `listening` | `good`, leaning 6 degrees toward the text | Eases over 240 ms on (0.16, 1, 0.3, 1) and stays. | The lean is instant. | Not from `PillState`: `shell/shell.qml` shows it for `rest` on the screen whose pill holds the keyboard. |
| `working` | `accent`, turning about the b | A 1 s beat: hold 300 ms, turn 120 degrees in 550 ms on (0.55, 0, 0.3, 1), hold 150 ms. A third of a turn looks like the start, so the loop is unseen. | A pulse that repeats every second: opacity 1 to `pulseLow` (0.3) and back, 500 ms each way, for as long as the face is `working` or `starting`. | `busy`, the optimistic "On it", mode `working`, or a sign-in under way. |
| `needs` | `warn`, with a filled radial glow behind (never a ring) that reaches 16 px from the stone's centre, 5 px past the stone and into the pill's padding, so it reads at 24 px | A cue: for 9.6 s (`cueMs`, six beats of 1.6 s) two knocks tipping 8 degrees, then a wait, with the glow breathing 0.25 to 0.6 on the same beat. Then the stone holds still, amber, with the glow held at 0.45, and plays one beat every five minutes (`remindMs`) while it needs you. A face that leaves `needs` and comes back plays the cue again. | No knocks; the glow is held at 0.45. | `PillState.needsYou`, or mode `setup` with `setupState` `choose` (which AI), `signed_out` or `offline`. The desk sets `needsYou` while at least one coding session is in `attention` (`DeskState.needsYou`, a `Binding` in `shell/DeskState.qml`): it asked something and still runs, or finished or failed, the person has not seen it since, and it is not the one in front. It stays set whether the Needs you card (which takes two rows) is up, folded to a strip or hidden under a full-screen window. It clears with the last row and when the socket drops. |
| `done` | `good`, then still | Once, 700 ms: squash to (1.06, 0.9) about the foot, a 3 px hop, a landing squash to (1.1, 0.84), a small rebound. | A 600 ms fade in from 0.3. | Mode `closing` after a turn that was not stopped and did not end in an error. |
| `stopped` | A 12 px `muted` square, radius 2.4 | None. | Same. | Mode `closing` and the turn was stopped. |
| `resting` | The stone as a hollow: the whole outline in `muted`, 1.5 px, over a fill of `muted` at 30% opacity, with the b cut in `ground` as on the other faces | None. | Same. | `PillState.resting` (agentd's setup state `resting`: the AI is out of plan or spending, or paused by hand), or a closing line of a turn the limit stopped halfway (`_cutOff`). |
| `offline` | The outline alone: 1.5 px `bad`, six round-capped dashes, one on each corner and each side; the b stays as a `bad` line | None. | Same. | Not connected after agentd was seen, or after the boot window passed. |

`PillState.face` picks the first match, in this order: disconnected (`starting` or `offline`), `needs`, `working`, `resting`, `closing` (`stopped`, `rest` on an error, else `done`), `rest`. The states are meant to differ in shape or motion as well as colour: rest is still, listening leans, working turns, needs knocks and glows and then holds the glow, done hops, stopped is a square, resting is a whole hollow outline, offline is a broken one. That is design intent; no test renders them in greyscale. `tests/test_stone_qml.py` does check that `resting` differs from `rest`, `offline`, `stopped`, `needs` and `working` by more than 40 pixels of the 24 by 24 slot. `starting` looks the same as `working`, and `done` looks like `rest` once its hop ends.

The pill's border is a separate rule in `shell/shell.qml`, first match wins:

| Condition | Border |
|---|---|
| `pillState.busy` (agentd reports a turn) | `accent` |
| This screen's pill holds the keyboard | `borderActive` |
| `face` is `offline` | `badLine` |
| Otherwise | `border` |

So the border turns orange only while agentd reports a turn. During the optimistic "On it", before agentd confirms, and during a sign-in, the face is `working` and the border is still `border`. The border width is `pillBorder`, and its colour change takes `slow` (300 ms).

While a turn can be stopped and the pointer is over the stone, the stone gives way to Stop: a 9 px `accent` square and the word `Stop` in `accentInk` on an `accentSoft` wash. It is not offered in the capsule the desk narrows the pill to under a full-screen window.

When no turn runs, a click on the stone opens the AI card (`shell/AiCard.qml`, `PillState.toggleAi`), and a second click, Esc or typing puts it away. It is a `glassLine` card on a `border` hairline with `radiusLine` corners, 360 px wide, one row per AI: the AI's name in `fg` and its state in `muted`, both at `smallSize`, and a switch. The switch repeats the kit's (`Style/Switch.qml`) by hand: 36 by 20, a 14 px knob, `borderStrong` when off, `accent` (`accentHover`, `accentPressed`) with an `accentFg` knob when on, and 0.4 opacity when it cannot be flipped. The card fades in `normal` and grows in `fast`. Its rows are agentd's: the switch follows what agentd sends, not the tap.

The word `widgets` opens the Widgets card (`shell/WidgetsCard.qml`, `DeskState.openWidgets`) above the pill in the same shape: a `glassLine` card on a `border` hairline with `radiusLine` corners, 360 px wide. Its title, `Widgets`, is `fg` at `textSize` in DemiBold, with a `×` in `muted` at its right. Under it is a row of 56 px for each widget: the widget's name in `fg` at `smallSize`, a three-part control at the right and the question the widget answers under them in `muted` at `captionSize`. The control is a pill 24 px high with a 1 px `border` outline, and its parts (Keep, When needed and Off, at `captionSize`) are 22 px high and 10 px wider than their words on each side. The part the widget is set to is `raised` with `fg` text, the others are `muted` and take `fg` under the pointer, and a part the widget cannot take is `faint` and does nothing. Nothing on the card is `accent`, because `accent` is the machine acting and this is the person choosing. `Reset the desk` ends the card, in `muted` at `captionSize`, and takes `fg` under the pointer. The card fades in `normal` and grows in `fast`. Its rows are agentd's: the raised part follows what agentd sends, not the tap.

What Bombadil noticed waits on a chip right of the pill (`shell/NoticedChip.qml`): `noticed 2` in `muted` at `smallSize` on `glassChip`, `chipHeight` high with a 1 px `border`, or `borderStrong` under the pointer and while its card is up. It has no dot, no colour and no motion, because it can wait. Its card (`shell/NoticedCard.qml`) looks like a card of the desk and not like the AI card: `glassCard` with `radius` corners and a 1 px `border`, 300 px wide, its title in `fg` at `headingSize`, Medium. A row has the person's own words in `fg` at `smallSize`, Medium, how often in `muted` and what would happen in `fg`, both at `captionSize`, and one button in `accent` with `accentFg` words; `Not now`, `Never` and `Other ways` are bare `muted` text that takes `fg` under the pointer. A 1 px `border` line stands between the rows. The card comes and goes at once, with no fade ([the shell](../architecture/shell.md#the-noticed-chip-and-its-card)).

## Session chips, dots and the peek

The bar draws the coding sessions ([Coding sessions](../architecture/coding-sessions.md)) from agentd's `dev` message. `shell/DevState.qml` holds the message and decides each dot's look; `shell/SessionChips.qml` draws the chips and dots; `shell/SessionPeek.qml` draws the box over a hovered dot; the empty pill's line is in `shell/shell.qml`. All of it reads `Kit.Theme`, and none of it holds a colour literal.

| Part | What it is |
|---|---|
| The row | A row of its own in the bar's column, between the queue chips and the app chips, and present only while a session exists. `SessionChips` sits 14 px in from the left of a row as wide as the pill, so the chips are above the pill's left end. The bar's exclusive zone grows by the row and the column's spacing, and the desk's rails stop above it (`DeskState.rowZone`). |
| A project chip | `glassChip`, `chipHeight` (28) high with `radiusLine` corners, which is half the height, and a 1 px border in `border`, or `borderStrong` while one of its sessions waits (the colour changes in `slow`). It holds the project's name in `muted` at `captionSize`, at most 120 px wide, then a dot for each session, 5 px apart. Chips are 6 px apart. |
| The fold | With more than three projects the chips fold into one of the same look that reads `4 projects · 1 waiting` in `muted` at `captionSize`. A click opens the project chips, and they close again when three or fewer remain. |
| A dot | A 10 px disc. A click, or a hover, counts within 4 px of it. A colour change takes `normal`. |
| The peek | `glassPill` with `radius` corners and a 1 px `border`, 220 to 420 px wide. Its first row is an 8 px disc in the dot's colour, the session's title in `fg` at `smallSize` and medium weight, and its state words in `muted` at `captionSize` (`Claude · working`, with ` · yours` or ` · own copy`). Under it come the session's last three lines and, when it is not among them, the line the session asked or ended with, in `muted` at `captionSize`, cut at five lines. agentd builds them from the tool's hooks and never from a model. The peek takes no clicks and is outside the bar's input mask. |
| The line | While a session waits, the empty pill's placeholder is the session's line followed by three spaces and `⇥`, in `accentInk` instead of `muted`, in place of `Ask anything` and of the resting hint. `Starting` and `Waiting for agentd…` outrank it. Tab in an empty pill goes to an open list card first, then to the chips of a notice on the line, and else, while any session exists, asks agentd for the next waiting session and gives the keyboard back. While a notice is on the line the `⇥` is left out, because Tab goes to the notice. |

A dot's look is the first match of `DevState.look`:

| Look | When | Colour | Besides colour |
|---|---|---|---|
| working | the session works | `accent` | Its opacity pulses between 1 and `pulseLow`, 600 ms each way, whatever the motion setting: nothing in it moves, and the pulse is the form the stone falls back to ([Reduced motion](#reduced-motion)). |
| your turn | the session asked something, or finished and has not been looked at | `accentInk` | A halo: a 16 px ring, 2 px wide, in `accentInk` at 33% alpha. |
| failed | the session failed | `bad` | None. |
| asleep | the session sleeps or is not running | `borderActive` at 70% opacity | None. |
| idle | anything else, such as ready, or finished and already seen | `muted` | None. |

A session the person started by hand is drawn as a 2 px ring in its colour and not as a disc. `tests/test_sessions_qml.py` checks the looks, the peek's words, the click and the fold; nothing checks the colours, which are tokens ([Tests](#tests)).

## The cards of connections

The person's connections (Slack, the work tools, and web pages' notifications; [Messages and connections](../architecture/connect.md)) put three kinds of card in the bar beside the diagram: a `message` (the last messages of a thread, a box to reply in and a button), a `task` (a work item with a box for each field it takes, and a button) and a `list` (rows, each with a mark and up to two buttons). `shell/CardHost.qml` holds all four kinds. It is a `glassLine` card on a `border` hairline with `radiusLine` corners, with the title in `fg` at `lineSize` and DemiBold, the source word (`Slack`, `Linear`, `Connections`, or the app of a notification) in `muted` at `captionSize`, the ×, and the card's one sentence under the body. It builds the face for the card's type when the card comes and drops it when a card of another kind does. A message card, a task card, the day and the card of words are up to 560 px wide and any other list card 480 (`preferredWidth`), and never wider than a picture may be on that screen ([Shape and space](#shape-and-space)). A diagram keeps the width of the pill. The bar's notification server (`shell/Notifications.qml`) draws nothing: a web page's notification is the line above the pill, and a message card when the person presses Reply.

| Part | Look |
|---|---|
| The message face (`shell/MessageFace.qml`) | The last six messages of the thread, oldest first, scrolled to the newest. Each has who in `fg` at `smallSize` (`You` in `muted`), when in `muted` at `captionSize`, and the words at `textSize`: `fg` while unread, `muted` once read. An unread message has a dot of `gapSmall + 2` in `fg`. Under the thread: the box, the bar below it, and beside the send button a compact quiet button `Open in <service>` (alone where there is nothing to answer). |
| The task face (`shell/TaskFace.qml`) | The service's status in `muted` at `smallSize`, why the item is the person's in `fg` at `textSize`, then each field as a label in `muted` at `captionSize` over a box the person can change (one line, a `YYYY-MM-DD` date, or two to six lines) or, where only the service can say, the words in `fg`. Then the bar. |
| The list face (`shell/ListFace.qml`) | A row each, at least `rowHeight` high with `radiusSmall` corners, in `raised` while the pointer is on a row that opens something. A mark, the title at `textSize` (`fg`, DemiBold while new), a line under it in `muted` at `smallSize`, the time in `muted` at `captionSize`, and up to two compact buttons, `primary` or `quiet`. Rows in groups, as Autopilot's are, have the group's name in `muted` at `captionSize` above the first row of each. A list that is a day (`layout: "day"`) has the time first, in `monoFamily`, in a column of its own in place of the mark, a 1 px `border` line between the rows, and beside the time a 3 px bar in `bad` for what is due and in `fg` for what is on now; what overlaps has a small `alert-triangle` in `warn` before the words that say so ([the contract](../CALENDAR.md#the-day)). The card of words (`layout: "words"`, [what you can type](../design/what-you-can-type.md)) has no mark: the words in a column of their own (a terminal's command in `monoFamily`) with what each does beside them in `muted` at `smallSize`, and a row is at least `chipHeight` high. |
| A row's mark, except on a day | A shape and a colour for each of six states: `ok` the `check` icon in `good`, `warn` the `alert-triangle` in `warn`, `bad` the `x` in `bad`, `new` a dot of `gapSmall + 2` in `accent` with a DemiBold title, `gone` the `minus` in `faint` with the title in `muted` and the row at 0.7 opacity, `active` the `circle` in `info`. |
| The box (`shell/CardBox.qml`) | A `sunken` well with `radiusSmall` corners and plain text in `fg` at `textSize`. The outline is 1 px `border`, `borderStrong` under the pointer, and 1.5 px `borderActive` while it holds the keyboard. The placeholder is `faint`. The selection is a wash of `fg` at 28%, not the accent. A box of several lines is three lines high at least and grows to eight, then scrolls; a box of one line takes no line break. Read-only, it is drawn at 0.7 opacity. |
| The button (`shell/CardButton.qml`) | `raised`, `overlay` under the pointer and `panel` while pressed, `controlHeight` high with `radiusSmall` corners and its label at `textSize`; in a row it is compact: `chipHeight` high, a pill, at `smallSize`. Three tones: `quiet` has a 1 px `border` edge and a regular label, `primary` a 1 px `accent` edge while it can be pressed, and `send` a 2 px `accent` ring while it can be pressed. One that cannot is at 0.5 opacity with its label in `muted`. The keyboard's place is a second line of `focusRing` in `borderActive` outside the button. |
| Under the box (`shell/DraftBar.qml`) | Warnings in a block with a `warn` wash at 12% and a 1 px `warn` border at 50%, an `alert-triangle` in `warn` and each sentence in `warnInk` at `smallSize`. Then what became of the press: `Sending…` in `muted`; a `check` in `good` with the receipt in `fg` and a compact `Open in <service>` button; or, after a press that may have gone, the sentence in `warnInk` and a tick box (`borderStrong`, `borderActive` while it has the keyboard) that reads `I looked in <service>`. A note in `muted`, a refused press's line in `badInk`. Last, the button and, while it is ringed, `Yours: <button>` in `accentInk` at `captionSize`, Medium. |
| A face's own scroll (`shell/CardScroll.qml`, `shell/ScrollThumb.qml`) | A column as tall as its rows up to the face's `maxHeight`, then a scroll with a thumb `focusRing` wide in `borderStrong`, drawn only when there is more. The reply box and its button stay outside what scrolls. |

`shell/Draft.qml` has no look: it holds the rules that make the button the person's, and the architecture page owns them. What a fork changes in these faces is a token or a size, and what it must keep is:

- **The ring is for a press that is the person's and ready.** The `send` tone draws its ring only while the button can be pressed (`ringed` in `CardButton`), and `DraftBar` writes `Yours: Send` (or `Create`, `Comment`) in `accentInk` exactly while the ring is there. A button that cannot be pressed is dimmed, takes neither a click nor a key and says nothing about why: the card's own line says what there is to say. A notification's button, `Copy and open`, is `quiet` and has neither the ring nor the label, because it sends nothing.
- **Orange belongs to the button that sends.** The box has no accent: its selection is a wash of `fg` and its focus is `borderActive`. A `primary` button is the one thing to do in its row and has an `accent` edge.
- **A state is never colour alone.** Every mark of a list row is a shape and a colour, and a warning has its triangle. On a day the bar and the triangle stand beside words (`due`, `now, until 10:50`, `Clash: …`).
- **Warnings are the machine's words, in amber.** The sender's words are never drawn in `warn` or `warnInk`.
- **Other people's words are plain text.** Every `Text` of these faces sets `textFormat: Text.PlainText`, and `tests/test_connect_cards_qml.py` fails one that does not.
- **The box shows what would be sent.** It goes read-only once the draft is sending, sent or may have gone. `tests/test_connect_cards_qml.py` holds the rest of the rule: the button lights only for exactly what the box holds.
- **Tokens, not literals.** The faces read `Kit.Theme` and hold no colour literal, as `tests/test_theme.py` requires of every file in `shell/`.

## Type

`fontFamily` is `Inter`, which the image installs (`inter-font` in `iso/packages.x86_64`). `monoFamily` is the generic `monospace`, for commands and code. Numbers that tick use tabular figures (`font.features: { "tnum": 1 }`, as in `Stat`, the line's seconds counter and the count on the Tips card). The style names below come from [the design note](../design/design-system.md#type); the code has only the size tokens.

The shell group:

| Style | Size | Token | Where |
|---|---|---|---|
| `pill-input` | 16 | `promptSize` | What you type in the pill. |
| `line` | 15 | `lineSize` | The line above the pill and the picture's title, the × that puts a notice away. |
| `meta` | 13 | `smallSize` | The clock, the seconds counter, chip prompts, `Stop`, the AI card's rows, the names on the Widgets card, the labels of found and notice chips, the title in a session's peek. |
| `shell-caption` | 12 | `captionSize` | Line buttons, the labels and `run now` of queue chips, `can’t be undone`, the launcher hint, a found chip's hint, the `+N` that counts waiting notices, a session chip's project name and the fold chip's words, the state words and lines in a session's peek, and on the Widgets card the question under a widget, the parts of its control and `Reset the desk`. |
| `command` | 12, `monoFamily` | `captionSize` | The exact command under a marked step, in `warnInk` or `badInk`. |

The apps group:

| Style | Size and weight | Token | Where |
|---|---|---|---|
| `body` | 14, 400 | `textSize` | `Body`, rows, controls. |
| `caption` | 12, 400, `muted` | `captionSize` | `Caption`, secondary lines. |
| `label` | 12, 500 | `captionSize` | `Stat` labels, `Badge`. |
| `heading-3` | 14, 600 | `textSize` | `Heading { level: 3 }`. |
| `heading` | 17, 600 | `headingSize` | `Heading { level: 2 }`, dialog titles, the title row of `AppWindow`. |
| `title` | 22, 700 | `titleSize` | `Heading { level: 1 }`. |
| `stat` | 22, 600, tabular | `titleSize` | `Stat` values. |
| `display` | 34 | `displaySize` | One big number or word per view. No token holds a weight; the note gives 34/700 ([known gaps](#known-gaps)). |
| `mono` | 13 | `monoFont` | Paths, code, hashes. |

Keep text between 12 px and 34 px. Every `Text` and `TextField` in `shell/*.qml` must set the family (`tests/test_theme.py`). In the kit, `Label` sets `Theme.font`; other controls inherit the application font that the engine sets.

## Shape and space

Things that speak are fully round, with a radius of half their height. Things that hold have `radius`. Controls have `radiusSmall`. This is the principle [one design language](../principles.md#one-design-language).

| Token | Value | For |
|---|---|---|
| `radiusPill` | 26 | The prompt bar (`pillHeight` 52). `tests/test_theme.py` requires `pillHeight` to equal twice `radiusPill`. |
| `radiusLine` | 14 | The line above the pill, the picture above it, the AI card and the Widgets card. Chips (28 or 30 high) and strips (28) are pills too: `radius` is half their height. A session's project chip and the chip that folds them are 28 high and use `radiusLine`, which is half that. |
| `radiusLineButton` | 12 | Undo and Details (24 high). |
| `radius` | 12 | Windows, cards, panels, popups, the peek over a session's dot. Hyprland's `rounding` matches it. |
| `radiusSmall` | 8 | Controls and rows. |
| `gapSmall` | 6 | Between tightly related siblings; Hyprland's inner gap. |
| `gap` | 12 | Default spacing between siblings; Hyprland's outer gap. |
| `pad` | 16 | Padding inside a card or window. |
| `controlHeight` | 36 | Buttons, fields, combo boxes. |
| `rowHeight` | 44 | List rows, the toolbar. |
| `chipHeight` | 28 | Queue chips, notice chips, a project's chip of coding sessions and the chip that folds them, the `noticed` chip, the chip of what a turn kept; the desk's strips. |
| `pillHeight` | 52 | The prompt bar. |
| `pillMaxWidth` | 900 | The widest the pill, the line and the picture grow on a screen that is not the desk's, and the widest the setup chips and app chips rows grow. On the desk's screen the pill's width is `DeskState.pillWidth`, which holds its own literals: 100 in the capsule, 360 while any window shares the stage, and between 360 and 900 when the stage is open. A picture there is as wide as the pill, except beside a window: the pill stays 360 but a picture may take up to 560 (less where the rails and strips leave less room), set by `DeskState.pictureWidth` ([known gaps](#known-gaps)). The bar's column sits 12 px from the screen's edge, a literal equal to `gap` (`margins: 12` in `shell/shell.qml`). |
| `railWidth` | 300 | A desk card's width (`DeskTheme.cardWidth`). |
| `pillBorder` | 1.5 | The pill's border width. |
| `focusRing` | 2 | The width of the line round what has the keyboard on a card of connections (a button, a row, the tick box) and on a notice (a chip, the ×), and of a card's scroll thumb. The kit's `Style/FocusRing.qml` does not read it and writes 2 itself. |

Hairlines between surfaces are 1 px; there is no token for it. Other widths: the pill is `pillBorder` (1.5); a focused text field, text area, spin box and editable combo box, and the unchecked outline of a check box and radio button, are 1.5; a slider handle's border is 3; the focus ring is 2. The focus ring is drawn by `Style/FocusRing.qml`: 2 px in `accent`, 3 px outside the control by default (`inset: -3`), inside for list rows and tabs. Disabled controls fade to 0.4 opacity.

## Motion

The stone's four movements each mean one thing: rolling is working, a knock is waiting on you (a cue of ten seconds and then one beat every five minutes, not a loop), a hop is done, a lean is listening. A fifth carries state too: the dot of a working coding session pulses (600 ms each way, `shell/SessionChips.qml`). The rest of the shell and the kit fade, slide, fold and spin without carrying state, and all of it goes instant under reduced motion ([Reduced motion](#reduced-motion)). This is the principle [quiet at rest](../principles.md#quiet-at-rest).

| Token | Value | For |
|---|---|---|
| `fast` | 120 ms | Hover and press colour changes, popup and tooltip fades, the line's height changing, the width of the stone's box when Stop appears, the AI card's and the Widgets card's height and the AI card's switch's slide. |
| `normal` | 200 ms | Fades: the line, the AI card, the Widgets card, a session dot's colour, modal backdrops, dialogs, drawers, page slides, chart growth, the tab underline, and the picture above the line, which fades in while it rises 14 px and does not animate its height. |
| `slow` | 300 ms | The pill's border colour, a session's project chip's border colour, and the wallpaper picture's fade-in and dimming. |
| `pulseLow` | 0.3 | The dimmest point of the reduced-motion pulse: the stone's working pulse, the pulse that stands in for the kit's `BusyIndicator` arc and indeterminate `ProgressBar` segment, and the pulse of a working session's dot, which runs whatever the motion setting. |
| `reducedMotion` | `false` | The switch: a writable bool, false until the shell or the app runtime sets it from `BOMBADIL_REDUCE_MOTION=1`. |
| `duration(ms)` | function | `ms`, or 0 while `reducedMotion` is true, for a duration that is not `fast`, `normal` or `slow`. |

`fast`, `normal` and `slow` read 0 while `reducedMotion` is true, so a `Behavior` or `Transition` that takes its duration from one of them goes instant with nothing more. They are for animation durations only, never for a `Timer` interval or a delay. A loop or a spinner gates on `reducedMotion` and has a still version ([Reduced motion](#reduced-motion)).

The desk keeps three durations in `shell/DeskTheme.js`: `foldMs` 150 (a card folds), `unfoldDelayMs` 400 (a card returns that long after the window over it is gone) and `washMs` 600 (a row's colour washes over a card's left edge). `shell/DeskState.qml` adds `pillAnimMs`, 150 ms, for the pill's width when the desk's mode changes, and `settleMs`, 500 ms, which is a timer and not an animation: after a drop, the card it came from stays dimmed that long or until agentd answers. Its row timers (`tickMs`, `doneStaysMs`, `goneMs`) are on [the desk page](../architecture/desk.md). None has a token in `Theme.qml`. `DeskTheme.js` is a library script that cannot read the Theme, so the desk wraps the durations of its animations where it uses them, as `Kit.Theme.duration(T.washMs)`, and they are 0 under reduced motion; the values themselves do not change.

Windows and panels slide on the bezier (0.16, 1, 0.3, 1): `share/hypr/bombadil.lua` defines it as the curve `ease` for windows, special workspaces and fades. The stone's lean uses the same curve. The same file turns Hyprland's `layers` animation off, because the bar is a layer, and a layer that slid whenever it was resized swung the pill each time a picture appeared or grew.

How long the line above the pill stays: `fadeAfter` in `shell/PillState.qml` sets it, and the timer in `shell/StatusLine.qml` fades the line.

| The line | Stays |
|---|---|
| After a turn; the line that says the AI rests; the line of what was found | 12 s |
| A local answer | 5 s |
| After an undo | 15 s |
| After a picture; a setup message that says the AI is ready ("Signed in to Claude…", "Claude is back…"); "Lost touch with the agent. Reconnecting." | 8 s |
| "Not connected to the agent yet." typed into the pill | 4 s |
| A receipt picture that arrives with a turn's line | At least 15 s; a receipt fades with its line. |
| A picture the person asked for (`pictureStays`: a card that is neither a receipt nor half drawn) | Until the picture goes: Esc, its ×, a newer picture, the next turn, or a window that opens on the stage (`windowOpened`). The timer sleeps meanwhile. A card with a box the person is writing in (`composing` in `shell/PillState.qml`: the box has the keyboard or words in it) is kept through the next turn and through a window that opens, and Esc or its × puts it away. A picture that comes while the person writes waits until the card has gone or nobody writes in it. |
| A turn that changed something, or tasks that ran together and changed something; the answer that a word was made, which has its own Undo | Until the next prompt or until Esc puts it away, with Undo; it fades like any other line while a notice waits. |
| A notice | The pill never ends one: it stays until agentd ends it (`notice_end`) or the person puts it away with its ×. A warning that has been on the line for 12 s (60 s with the pointer or the keyboard on it) counts as read, and then the line before a meeting takes its place until that line goes. One the person asked for (`keep`) takes the place of a line that stays: the setup line, and the line of an open card after its 12 s. |
| A message flashed over the line | 3.5 s, or 8 s for the answer to "why", for a promise that comes true during a turn and for the line before a meeting that comes during one; 6 s for the words of a task that ended while others run, and 12 s when its `done` chip shows them again. |

An `error` event that belongs to no turn sets no time of its own and keeps the previous one. Hovering the line, the picture or a found chip on any screen keeps it.

### Reduced motion

`BOMBADIL_REDUCE_MOTION=1` is the one switch, and [Motion, and reduced motion](../MOTION.md) is the contract page: the rule, a table of what every surface does, how to honour it in a component and how it is tested. `shell/shell.qml` reads the variable when it starts and a `Binding` writes it to `Kit.Theme.reducedMotion`; the app runtime does the same on each app's own engine (`set_reduced_motion` in `src/bombadil/appkit/engine.py`). Nothing in the repository sets the variable, so it is a switch to set by hand ([how](../MOTION.md#turning-it-on)), and it is read once, when the shell or the app starts.

Under it `fast`, `normal` and `slow` read 0 and `Theme.duration(ms)` is 0, so whatever animates with them is instant: the kit's controls (`StackView` slides and `Dialog` scaling among them), the charts and the diagram, the line, the picture, the AI card, the Widgets card and the chips in the bar, and the desk's fold, strips, pill width and wash. The desk's 2000 ms ring holds still. `BusyIndicator` and the indeterminate `ProgressBar` hold still and pulse their opacity between 1 and `pulseLow`, as the stone does while it works. The stone's lean is instant with its other movements, and the shell hands the switch on to the stone and to `Wallpaper`, which fades its picture and its dimming in 0 ms. A stone that needs you never knocks under it and holds its glow. The Tips scenes honour it: the card's picture is a still frame whatever the switch says, the Tips app draws three stills and starts no clock, and the card's turn and its arrows fade through `normal` and `fast` (`reducedMotion` in `share/qml/Bombadil/TipScene.qml`, `shell/TipsCard.qml`). The 600 ms pulse of a working session's dot runs under it too: nothing in it moves, it is the pulse the stone falls back to, and `tests/test_motion.py` lists it as an allowed loop. The same test fails any animation in `shell/`, the kit or the built-in apps that does not honour the switch, and allows the Tips scene's clock, which `play()` never starts under it. Not reached: Hyprland's own slides and fades for windows (see [Motion](#motion)) and Qt's own scrolling inertia and cursor blink.

## Depth

No shadows on the ground. A popup, menu, combo box list or dialog gets the two-layer shadow of `Style/Shadow.qml`: two translucent rounded rectangles in `sunken`, at 16% and 30% opacity, no shader. Tooltips and drawers have none. A modal `Popup`, `Dialog` or `Drawer` dims its window with `sunken` at 60% and a modeless one at 25%; `Menu` uses 50% and 20%. The glass surfaces are meant to rely on blur behind them, not on shadows. `share/hypr/bombadil.lua` enables Hyprland's blur with size 6 and 2 passes; it has no layer rule for the bar's `bombadil-bar` namespace, so this page does not claim that the bar's glass is blurred.

## Ground: wallpaper and boot console

The desk's ground is `bg` from the kernel's console to the first window. The stages and where each takes its colour:

| Stage | Colour | Set by |
|---|---|---|
| The kernel's console | Colour 0 of its 16-colour palette is `bg`, colour 7 is `fg`. | The kernel parameters `vt.default_red`, `vt.default_grn` and `vt.default_blu`, which `scripts/console-palette.py` prints. They are pasted into `iso/efiboot/loader/entries/01-bombadil.conf` (the live system) and `packaging/bombadil/root/etc/default/grub.d/zz-bombadil-console.cfg` (an installed one). |
| Hyprland before the bar is up | `bg`, opaque. | `background_color = 0xff101214` in `share/hypr/bombadil.lua`. Hyprland reads it as `0xAARRGGBB`, and without the alpha byte it draws black. |
| The desk | `share/wallpaper/bombadil.png` over `bg`. | `shell/Wallpaper.qml`. |

The console palette takes colour 1 from `bad`, 2 from `good`, 3 from `warn`, 4 from `info`, 8 from `faint`, 9 from `badInk`, 11 from `warnInk` and 15 from `groundLight`. Six entries are literals that no token holds: 5 is `#9085e9` (the same as `series[6]`), 6 `#5cb3b0`, 10 `#8fd19a`, 12 `#8dbce6`, 13 `#b6aef2` and 14 `#8dd0cc`.

`shell/Wallpaper.qml` opens one window per screen on the Background layer (namespace `bombadil-wallpaper`) where the only presses that do anything are a right-click and a long press (they ask the bar for the [desktop menu](../design/right-click-and-copy.md)), and `ExclusionMode.Ignore`, so it reaches the screen's edge. The window is `bg` and the picture fades in over it once, in `slow`. A picture of the user's own that will not load is replaced by the standard one, and if that will not load either the plain ground stays. A picture of the user's own is dimmed by a `bg` layer at `dim`, a literal 0.6: `tests/test_wallpaper.py` works out from `bg`, `panel`, `muted` and `glassChip` that `muted` text keeps at least 4.5:1 on the quietest glass over a white stripe (4.66 computed). The standard picture is drawn dark and is not dimmed. Where the user's picture is named, and the rest of the reasoning, is in [the boot and wallpaper note](../design/boot-and-wallpaper.md).

`scripts/make-wallpaper.py` draws the standard picture with every colour taken from tokens: `bg` lit toward `panel` from above and falling toward `sunken` at the corners, with the stone lying between `panel` and `raised` at its top, a hairline of `border` along its top edge and no orange. The stone's shape and its b are not tokens: the script reads them from `docs/brand/bombadil-mark.svg` by pattern, so that file must keep its name and its structure ([how, on the brand page](../brand/README.md#changing-it)). Nothing in it is lighter than `raised` except that hairline, so cards and the pill stay the lightest things on screen. It needs `pip install pillow numpy cairosvg`. Do not edit the PNG by hand.

```sh
scripts/make-wallpaper.py                # share/wallpaper/bombadil.png, 2560 by 1440
scripts/make-wallpaper.py --no-stone     # the ground and its light only
scripts/console-palette.py               # the three kernel parameters, on one line
scripts/console-palette.py --table       # the palette, one colour a line
```

## Iconography

The set is [Lucide](https://lucide.dev) (ISC licence, `lucide-static` 0.544.0, text in `share/qml/Bombadil/icons/LICENSE`): 86 SVGs in `share/qml/Bombadil/icons/`, eight of them added for mail (`inbox`, `mail`, `mail-open`, `reply`, `reply-all`, `forward`, `flag`, `paperclip`) and one, `mic`, for push to talk. Each is 24 by 24 with a 2 px stroke, round caps and joins, and `stroke="currentColor"`. They are Lucide's drawings with its licence comment and `class` attribute removed, at 0.544.0 except six of the mail icons (`flag`, `forward`, `mail`, `paperclip`, `reply` and `reply-all`), whose path or polyline data is an earlier Lucide release's drawing of the same icon (it matches lucide-static 0.344.0); `inbox` and `mail-open` are 0.544.0's. Five are saved under a shorter file name than Lucide's: `key` (Lucide `key-round`), `sliders` (`sliders-horizontal`), `trash` (`trash-2`), `wand` (`wand-sparkles`) and `refresh` (`refresh-cw`).

- Tint through the kit's `Icon`: `Icon { name: "check"; size: 16; color: Theme.muted }`. It draws with `IconImage`, which paints the SVG in `color`. `size` defaults to 18 and `color` to `fg`.
- On a stock button, `Button { icon.source: Theme.icon("copy") }`. `Theme.icon(name)` returns the URL of `icons/<name>.svg`. The style sets `icon.width` and `icon.height` to 16 on buttons, rows and tool buttons.
- Tint icons to their text colour: `fg`, `muted`, or a status ink.
- Do not mix in other icon sets or emoji. If an icon is missing, add it from Lucide with its name ([Extending it](#extending-it)).
- The `icon` in an app's `app.toml` names a file in this folder: `src/bombadil/apps.py` builds the desktop entry's `Icon=` from `icons/<icon>.svg`, and the built-in mail app uses `icon = "mail"` (`share/apps/mail/app.toml`).
- The mark is not part of this set. It lives in `docs/brand` and in the image's icon directories.

## Light-page use

The OS has one dark ground and no theme switch. Three tokens exist for the places that have a light ground: the README, the design pages, print and the QR code on the recovery key's card, which a phone reads best dark on light.

| Token | Value | For |
|---|---|---|
| `inkOnLight` | `#15181b` | The mark and text on a light page: 16:1 on `groundLight`. |
| `groundLight` | `#f2f3f4` | The light page's ground. |
| `accentOnLight` | `#b4532f` | The accent for the dot of the i and links: 4.48:1 on `groundLight`. |

`bombadil-lockup-light.svg` uses `inkOnLight` and `accentOnLight`. `README.md` opens with a `<picture>` that shows `docs/brand/bombadil-lockup.svg` when the viewer prefers a dark scheme and the light lockup otherwise. The design pages in `docs/design/pages` repeat the three light tokens by hand as the light scheme's `--bg`, `--fg` and `--accent` (`bombadil-at-work.html`, `bombadils-voice.html`, `the-poor-man-switch.html` and `tips-and-your-desk.html` use `#f1f2f3` for `--bg`), and the OS values as `--os-*` variables (not every page declares every one). Nothing checks them, and they have drifted: five pages (`bombadil-tends-itself.html`, `bombadils-brain.html`, `building-on-bombadil.html`, `how-bombadil-feels.html` and `the-bombadil-desk.html`) set `--os-amber: #e0a84a` and `--os-red: #e06a6a`, where the tokens `warn` and `bad` are `#e0a93b` and `#d05555`. The pages' dark reading palette has its own `--bg` (`#0d0f11`), `--surface` (`#16191c`) and `--accent` (`#e08462`), which match no token; its `--fg`, `--muted` and `--line` equal `fg`, `muted` and `border`.

## Using the tokens

In an app or a kit component:

```qml
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Bombadil

AppWindow {
    title: "Example"
    Panel {
        Layout.fillWidth: true
        title: "Saved"
        RowLayout {
            spacing: Theme.gap
            Badge { text: "synced"; tone: "good" }
            Button { text: "Save"; highlighted: true; icon.source: Theme.icon("check") }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: Theme.controlHeight
            radius: Theme.radiusSmall
            color: Theme.alpha(Theme.warn, 0.14)
            border.color: Theme.warn
            Text {
                anchors.centerIn: parent
                text: "A step that touches the system"
                color: Theme.warnInk
                font.family: Theme.fontFamily
                font.pixelSize: Theme.captionSize
            }
        }
    }
}
```

`bin/bombadil-app check` loads this snippet without errors or warnings. `Theme.alpha(c, a)` returns the colour with another alpha and accepts a colour or a string such as a `series` entry. Colours, radii, spacing and fonts come from `Theme`; the agent's own rule for apps is "never hard-code a color" (`share/skills/bombadil-apps/SKILL.md`).

In the shell, import the kit as `Kit` and nothing else:

```qml
import QtQuick
import Bombadil as Kit

Rectangle {
    implicitHeight: Kit.Theme.chipHeight
    radius: implicitHeight / 2
    color: Kit.Theme.glassChip
    border.color: Kit.Theme.border
    Text {
        font.family: Kit.Theme.fontFamily
        color: Kit.Theme.muted
        font.pixelSize: Kit.Theme.smallSize
    }
}
```

`tests/test_theme.py` fails a shell file that imports the kit under another name, a shell `Text` without a font family, and any hex colour or `"white"` or `"black"` in `shell/*.qml`. The desk's files import `"DeskTheme.js" as T` and read `T.machine`, `T.cardWidth` and the rest of that file.

## Changing a token

This table is the reference for what repeats a value and what checks it. The ordered steps for a colour change, with the test files to run, are in [forking, recipe 8](../forking.md#8-change-the-colour).

| A value is copied to | Which values | What checks it |
|---|---|---|
| `shell/DeskTheme.js` | 18 colours, 5 values, `cardWidth` against `railWidth`, `stripHeight` against `chipHeight` | `test_desk_theme_matches_the_kits_tokens` |
| The tokens the shell and the design system name | 27 names must exist; `accent` must be `#d97757`; `pillHeight` must be twice `radiusPill` | `test_theme_carries_every_token_the_shell_and_the_design_system_name` |
| `shell/*.qml` | No hex colour and no `"white"` or `"black"` (`"transparent"` is allowed); every `Text` sets a family | `test_no_shell_file_hard_codes_a_colour`, `test_every_shell_text_sets_the_type_family` |
| `share/wallpaper/bombadil.png` | Drawn from `bg`, `sunken`, `panel`, `raised`, `border` by `scripts/make-wallpaper.py` | `tests/test_wallpaper.py`: the pixels against `bg`, `sunken`, `panel`, `raised` and `overlay`, and, where Pillow, NumPy and CairoSVG are installed, that the script redraws the committed file. Run the script again after a change. |
| The kernel parameters in `iso/efiboot/loader/entries/01-bombadil.conf` and `packaging/bombadil/root/etc/default/grub.d/zz-bombadil-console.cfg` | The console palette: `bg`, `bad`, `good`, `warn`, `info`, `fg`, `faint`, `badInk`, `warnInk`, `groundLight` | `tests/test_boot_console.py`: both files equal the output of `scripts/console-palette.py`. Paste its output after a change. |
| `share/hypr/bombadil.lua` | `bg` as `background_color`, written `0xff101214` | `test_hyprlands_own_background_is_the_opaque_ground` (the alpha byte `ff`, then `bg`) |
| The same file | `accent` and `border` as window border colours (with an alpha byte), 12 px rounding, gaps 6 and 12 | Nothing. |
| `share/lock/hyprlock.conf`, the lock screen | `bg`, `fg`, `panel`, `borderActive`, `muted`, `warn` and `warnInk`, written `rgb(101214)` | `tests/test_lock.py` compares each with `Theme.qml` |
| The installed icon `packaging/bombadil/root/usr/share/icons/hicolor/scalable/apps/bombadil.svg` | `panel`, `fg` | `test_installed_icons_need_no_svg_mask` in `tests/test_brand.py` |
| `share/grub/bombadil/theme.txt` | `bg` as `desktop-color`; `Inter Regular 16`. The file is in the tree and tested, but GRUB does not read it: the installer copies `background.png` (the ground with the mark) and makes the font, and `packaging/bombadil/root/etc/grub.d/000_bombadil_screen` uses those two for the disk-password screen ([the brand page](../brand/README.md#where-the-mark-is-used-in-the-product)) | `test_the_grub_theme_names_its_files_and_the_ground` |
| `docs/brand/*.svg` | `fg`, `accent`, `panel`, `border`, `inkOnLight`, `accentOnLight` | Only that they parse. |
| `docs/design/pages/*.html`, `share/skills/bombadil-apps/references/components.md` | In the pages, the three light tokens (`--bg`, `--fg`, `--accent`) and the OS values (`--os-*`); in the components list, the tokens apps use. The pages' dark reading palette is their own | Nothing. |
| `src/bombadil/appkit/native/highlighter.py` (`PALETTE`, used by the kit's `Editor`) | `accent` (keyword, heading), `faint` (comment), `fg` and `muted` as literals; six syntax colours that are not tokens | Nothing. |
| `tests/test_diagram_qml.py` | `border`, `warn`, `bad`, `accent`, `faint` and `info`, asserted as hex literals | The test itself: it fails when one of them changes, and the literal is then updated by hand. |
| `tests/test_pill_qml.py`, `tests/test_notice_qml.py`, `tests/test_desk_qml.py`, `tests/test_desk_drag_qml.py`, `tests/test_sessions_qml.py`, `tests/test_widgets_card_qml.py`, `tests/test_mail_app_qml.py`, `tests/desktop/driver.py` | In the harness pill of the first four and of `tests/test_sessions_qml.py` and `tests/test_widgets_card_qml.py`, `glassPill` as `#f01a1d21`, `pillHeight` as 52 and `radiusPill` as 26. In `test_desk_drag_qml.py`, also `fg` as `#e6e8eb`, which the test asserts as the colour of the drop mark. In the mail app test, `muted` as `#8b939c`. In the driver, `good`, `warn`, `muted` and `bad` as the stone's pixel colours (`#5fb36b`, `#e0a93b`, `#8b939c`, `#d05555`), `warn`, `accent` and `info` as the Machine card's colours, `bad`, `info`, `good` and `accent` (`#d05555`, `#5b9bd5`, `#5fb36b`, `#d97757`) as the Away card's dots, `fg` as `#e6e8eb` (a found chip's text, a card's ink and the drag's drop mark), `bg` as `(16, 18, 20)`, `dim` as 0.6, and `glassLine` in a docstring | Nothing. |
| `tests/test_desk_qml.py`, `tests/test_desk_cards_qml.py`, `tests/test_stone_qml.py` | `bg`, painted as a literal `#101214` ground behind what is under test (`GROUND` in the stone test) | Nothing: they keep passing after `bg` changes, so update the literal to keep them on the real ground. |

`DeskTheme.js` has eight more values that no test compares: `railMargin`, `railTop`, `railBottom`, `cardGap`, `stripGap`, `foldMs`, `unfoldDelayMs` and `washMs`.

## Logo files

The six files in `docs/brand` are catalogued, with their sizes and uses, in [the brand assets page](../brand/README.md#brand-assets). Do not rename them: `README.md` refers to the two lockups and `share/grub/bombadil/README.md` refers to `bombadil-mark.svg`. `scripts/make-wallpaper.py` also reads `bombadil-mark.svg` by pattern (a `<path ... mask=>` for the stone and the first `<path>` after `<mask` for the b), so its structure must stay too. Only the two redraw tests in `tests/test_wallpaper.py` catch a change, and only where Pillow, NumPy and CairoSVG are installed. The tokens they carry as literals are `fg`, `accent`, `panel`, `border`, `inkOnLight` and `accentOnLight`, and only their parsing is tested. The tile's corner radius is 28 units of 120, not the `radius` token. The four SVGs cut the b with an SVG `<mask>`, which Qt's SVG renderer ignores, so the installed icons, which Qt draws, are mask-free copies in `packaging/bombadil/root/usr/share/icons/hicolor/scalable/apps/` (`bombadil.svg`, also in `packaging/bombadil/root/usr/share/pixmaps/`, and the one-colour 16 px `bombadil-symbolic.svg`). A separate colour drawing for 16 px, and `LOGO=bombadil` in the installed system's `os-release`, are designed: no file in the repository provides either.

## Extending it

### 1. Add a token

1. In `share/qml/Bombadil/Theme.qml` add `readonly property <color|int|real|string> name: <literal>` with a one-line comment saying what it is for. Write the value as a literal: the tests read `Theme.qml` with a pattern (`tests/qml_theme.py`) that sees only these four types with a quoted string or a plain number, so a `var`, a `font` or a negative number is invisible to them. It also reads a motion token written `reducedMotion ? 0 : 120` as its designed value, 120; `reducedMotion` itself is a plain `property bool` and not listed. Alpha colours are `#AARRGGBB`; the two scripts for the wallpaper and the console see only six-digit colours.
2. If the desk needs it, add `var name = ...` at the start of a line in `shell/DeskTheme.js`, with a comment naming the token, and add the pair to `DESK_COLOURS` or `DESK_VALUES` in `tests/test_theme.py`. Without that entry the value is not compared.
3. If the shell must always have it, add the name to the list in `test_theme_carries_every_token_the_shell_and_the_design_system_name`.
4. Copy it by hand to any file in [Changing a token](#changing-a-token) that repeats it. If it is `bg`, `sunken`, `panel`, `raised` or `border`, run `scripts/make-wallpaper.py`; if it is one the console palette names, paste the output of `scripts/console-palette.py` into both boot files.
5. Add it to the tables on this page. If apps should use it, add it to the token list in `share/skills/bombadil-apps/references/components.md`.
6. Run the tests below and `bin/bombadil-app check tests/qml/style_gallery.qml --screenshot gallery.png`.

### 2. Add an icon

1. Take the SVG from Lucide at the version in `share/qml/Bombadil/icons/LICENSE` (0.544.0) and keep the drawing as it is: 24 by 24, stroke `currentColor`, 2 px, round caps and joins. Remove the `<!-- @license ... -->` comment and the `class` attribute, as in the existing files. Name the file in Lucide's lower-case hyphenated form. The five shorter names above are the exception: Lucide's own `key`, `trash`, `sliders` and `wand` are different drawings, and Lucide 0.544.0 has no `refresh`, so check the drawing and not only the name.
2. Save it as `share/qml/Bombadil/icons/<name>.svg`. Nothing needs registering for the kit: `share/qml/Bombadil/qmldir` lists QML types only, `Theme.icon("<name>")` builds the path from the file name, `cards.icon_names()` in `src/bombadil/cards.py` reads the folder, so a diagram node accepts the name at once, `src/bombadil/apps.py` accepts it as an app's `icon`, and `scripts/build-iso.sh` copies the whole `share` tree into the image.
3. Add the name to the `## Icons` list at the end of `share/skills/bombadil-apps/references/components.md`. That list is the one the agent is told to use (`src/bombadil/cards.py` and `src/bombadil/cardtools.py` point to it), so the agent does not know a name until it is there.
4. Use it with `Icon { name: "<name>" }` or `icon.source: Theme.icon("<name>")`, tinted to a text colour. Look at it in `tests/qml/style_gallery.qml` or a small app.
5. `tests/test_cards.py::test_the_kit_icons_are_the_only_icons` asserts only `wifi` and `shield`, so check the name by loading it. Do not add an icon from another set.

### 3. Add a state to the stone

1. Choose the face name and where it comes from. Faces that `agentd` events decide belong in the `face` binding of `shell/PillState.qml`, in the right place in its order. A face that only one screen shows is mapped in `shell/shell.qml` the way `listening` is: `face: win.summoned && pillState.face === "rest" ? "listening" : pillState.face`.
2. In `share/qml/Bombadil/Stone.qml`, `face` is a plain string. The colour comes from `fill` (`accent` while `rolling`, `warn` for `needs`, else `good`, and the one ink when `ink` is set), which reaches the shape through `paint` once `settle` has passed (at once with `animate` off). A face that is not the filled stone, like `stopped`, `resting` and `offline`, is its own item with `visible: stone.face === "<name>"`, and its name is excluded in `drawn`.
3. Give the movement a `SequentialAnimation` with `running: stone.animate && stone.face === "<name>" && !stone.reducedMotion` and an `onStopped` that puts the property back, and a second one for `stone.reducedMotion` that is still or fades. Use the pose properties (`lean`, `turn`, `knock`, `hopY`, `hopSx`, `hopSy`, `glowOpacity`) so the b keeps riding. A movement that waits on the person must end, as the knock does: it runs for `cueMs` and comes back once every `remindMs` (`cueing`), because a loop that never stops keeps the bar drawing every frame.
4. Take every colour from a token, through `fill`, `glowTone`, `greyTone` or `redTone` so that `ink` still turns it to one ink. The state must mean one thing, read without colour, and have a still version.
5. Add a test to `tests/test_stone_qml.py`: `mark.set(face="<name>")`, then `near(mark.at(x, y), THEME["<token>"])`, and `mark.snap("<name>")`. The `mark` fixture builds the stone with `settle=0`, so a colour shows at once; build `Mark(app, tmp_path, settle=400)` to test the first frames, and set `cueMs` and `remindMs` short to test a cue. If the face has a trigger, add it to `tests/test_pill_qml.py` with `face(bar)` (the resting face's triggers are in `tests/test_rest_qml.py`). If the border should change, edit the border rule in `shell/shell.qml`.
6. Update the table and the diagram on this page, and the pages that list the faces: `docs/brand/README.md`, `docs/architecture/shell.md#the-stone`, `docs/roadmap.md` and the note's table of states ([the design note](../design/design-system.md#the-pills-states)). If a Tips scene may show the face, add it to `FACES` in `share/qml/Bombadil/TipScene.js`.

### 4. Add a component that respects the tokens

1. Create `share/qml/Bombadil/<Name>.qml`. It needs no import for `Theme`: it is in the same module. `share/qml/Bombadil/Badge.qml` is a short example.
2. Register it in `share/qml/Bombadil/qmldir` as `<Name> 1.0 <Name>.qml`. Only `Theme` and `Fmt` are `singleton`.
3. Use roles, not hex: `Theme.panel`, `Theme.raised`, `Theme.border` for surfaces, `Theme.fg`, `Theme.muted` for text, `Theme.tone(name)` for a tone, `Theme.alpha(c, a)` for a wash. Set `font.family: Theme.fontFamily` and a size from the type tokens. Use `Theme.fast`, `Theme.normal` or `Theme.slow` for the duration of an animation (they read 0 under reduced motion), `Theme.duration(ms)` for any other duration and `Theme.reducedMotion` to gate a loop and give it a still version ([how](../MOTION.md#how-to-honour-it-in-a-new-component); `tests/test_motion.py` fails a component that does not). Use `Theme.radius` or `Theme.radiusSmall`, and `Theme.icon(...)` through `Icon`.
4. Follow the style's states where they apply: hover `raised` or `overlay`, pressed `overlay` or `panel`. `FocusRing` and the `opacity: enabled ? 1 : 0.4` fade belong to the `Bombadil.Style` controls, not to the kit: `FocusRing` is declared `internal` in `share/qml/Bombadil/Style/qmldir`, so a kit component or an app cannot use it, and no file in `share/qml/Bombadil/*.qml` uses either. A component built on a stock control (`SearchField` on `TextField`, `ConfirmDialog` on `Dialog`) gets the style's look for that control. One that draws its own surface (`ListRow`, `Badge`) has neither, and writes any hover, pressed or disabled state itself.
5. Add it to `tests/qml/components_gallery.qml`. For apps to find it, add it to `share/skills/bombadil-apps/references/components.md` and to "The kit at a glance" in `share/skills/bombadil-apps/SKILL.md`, which is what the agent reads first. [The app kit doc](../architecture/app-kit.md#add-a-kit-component) owns the full recipe and the catalogue. A component that only the shell and the built-in apps draw is internal instead: it stays out of the skill ([Internal components](../architecture/app-kit.md#internal-components)).
6. Run `bin/bombadil-app check tests/qml/components_gallery.qml` (add `--screenshot components.png` to look at it). No pytest file loads the gallery, so this is the check that a component loads.

### 5. Style another control

`Bombadil.Style` is a Qt Quick Controls style. Each control is one file, `share/qml/Bombadil/Style/<Control>.qml`, built on the template with `import QtQuick.Templates as T` and `import Bombadil`, and listed in `share/qml/Bombadil/Style/qmldir`. A control that is not listed falls back to `QtQuick.Controls.Basic` and follows the palette that `Style/ApplicationWindow.qml` and `share/qml/Bombadil/AppWindow.qml` set (`_paletteRoles` and `_disabledRoles` in `AppWindow.qml`), as the comment at the top of `Style/qmldir` says. Check how the fallback looks in an app before writing a file.

1. Create `share/qml/Bombadil/Style/<Control>.qml` as `T.<Control> { ... }` with `import QtQuick`, `import QtQuick.Templates as T` and `import Bombadil`. Copy a neighbour of the same shape: `Frame.qml` for a container, `ToolButton.qml` for a button.
2. Give it `implicitWidth` and `implicitHeight` from its background and content, and a `background` and `contentItem` drawn from `Theme` roles, with `Theme.radiusSmall` for a control and `Theme.fast` for colour fades.
3. List it twice in `Style/qmldir`, as `<Control> 2.0 <Control>.qml` and `<Control> 6.0 <Control>.qml`, in the alphabetical block above the `internal` lines.
4. Add the states the neighbours have: hover, pressed, checked, a `FocusRing { visible: control.visualFocus }` inside the background for a control that takes focus, and `opacity: enabled ? 1 : 0.4`. `FocusRing`, `Shadow` and `EditMenu` are `internal` helpers: they are for files in `Style/` only.
5. Add the control to `tests/qml/style_gallery.qml` in its states and run `bin/bombadil-app check tests/qml/style_gallery.qml --screenshot gallery.png`.

## Principles it keeps

- [Colour says who](../principles.md#colour-says-who): colours are picked from the tokens by meaning. The trap is using `accent` because it looks good; it is the machine's colour, and a second use for decoration weakens every orange mark on screen. The same goes for a state that is nobody's: the AI resting is `muted`, not `warn` or `bad`.
- [One design language](../principles.md#one-design-language): the shell, the apps, the wallpaper and the boot console read the same `Theme`. The trap is a literal: a hex colour or a size typed into a file is a second design that drifts, and the tests catch it only in `shell/*.qml`, in the wallpaper picture and in the console parameters. Editing the wallpaper PNG by hand, or changing a ground token without running `scripts/make-wallpaper.py`, is the same trap.
- [Quiet at rest](../principles.md#quiet-at-rest): the stone's four movements each mean one thing. Most control motion is a fade or a slide of 120 to 200 ms; `Dialog` also scales, the combo box arrow turns, and the busy indicator and the indeterminate progress bar loop. A movement that waits on the person ends: the knock plays for ten seconds and then one beat every five minutes, because a loop that never stops keeps the bar drawing every frame ([the idle cost](../IDLE-COST.md)). The trap is a movement that means nothing or has no still version, such as a loop that ignores reduced motion; `tests/test_motion.py` fails an animation in the shell, the kit or the built-in apps that does, and Hyprland's own window slides have none (see [known gaps](#known-gaps)).
- [Original](../principles.md#original): the character is in how the stone moves. The trap is decoration that carries character instead: a face, a mascot, or a mark drawn in orange.
- [Something true in 200 ms](../principles.md#something-true-in-200-ms): `PillState.submit` makes the face `working` and the line `On it` on the keypress, before agentd answers (while the AI rests it shows the resting line at once instead, and never `On it`). The stone changes colour at once (once its first 400 ms have passed), the line fades in over 200 ms and grows over 120 ms, and the border, which waits for agentd to report the turn, eases over 300 ms. The trap is a design that waits for an animation or for agentd before it shows the state.

## Tests

| File | Covers |
|---|---|
| `tests/test_theme.py` | The parity of `DeskTheme.js` with `Theme.qml`, the required tokens, no colour literal and a font family in every shell file, the import path and launcher, and that `bin/bombadil-shell` gives Qt 2000 ms to wait for the compositor's answer to a frame unless the person set another value (`QT_WAYLAND_FRAME_CALLBACK_TIMEOUT`). |
| `tests/test_brand.py` | The installed icons, no masks in them, the README banner, the PNG sizes, the GRUB theme. |
| `tests/test_stone_qml.py` | 33 tests. Each face rendered offscreen and read back pixel by pixel: colours, the b staying inside the stone in every pose, a third of a turn looking the same, two knocks, the pulse, the hop, the first 400 ms painted `good`, the glow's reach past the 24 px slot, and for `resting` a grey whole outline over a faint fill with the b cut in, still, unlike every other face. The knock as a cue: it plays on arrival, holds still amber and glowing, plays one beat at the reminder and again when the face leaves `needs` and returns, and never under reduced motion (`cueMs` and `remindMs` set short). `animate: false` painting at once and running nothing, even with reduced motion on; `ink` drawing every face in one ink with no state colour; and `small` as the 16 px drawing, held to the path in `bombadil-symbolic.svg`, with all three at their defaults leaving the pill's stone as it was. Skipped without PySide6 and its system libraries. |
| `tests/test_pill_qml.py` | `PillState.face` through a turn, a stop, setup, a session that waits (`needsYou`) and a lost connection, the line's timing and the font families the line uses, and the keyboard of a card with a box (the card that comes of the person's Reply takes it, one that arrives on its own does not). |
| `tests/test_rest_qml.py`, `tests/test_found_qml.py`, `tests/test_notice_qml.py` | The pill while the AI rests (the resting line and its face, the empty field's hint, the waiting chips, the AI card and its switches), the found chips, and the notices on the line (their chips, the red edge of a warning, the orange of a primary chip). The first two also check that what they draw uses `fontFamily`. |
| `tests/test_desk_qml.py` | That the desk writes `needsYou` into the pill, keeps it through a fold, a window and the capsule, and clears it when the socket drops. Also the Away card: its rows and their dots (`bad`, `info` and `good` for what failed, who waits and what finished), the buttons `Open`, `Why?` and `Undo`, a tap on a row, on the title or on the line under it putting the card away, its strip text (`back · 3 things`), a message with odd rows being cleaned, and the card going and coming back with the socket. |
| `tests/test_sessions_qml.py` | 6 tests. `DevState`, `SessionChips` and `SessionPeek` driven by `dev` messages offscreen: a chip for each project and a dot for each session with the look its state gives (`working`, `turn`, `failed`, `asleep`), the peek's title, state words and lines on hover, a click sending `dev` `open`, or `why` for a red dot that stopped, the fold at four projects (`4 projects · 1 waiting`) and its reset, a session started by hand drawn among the dots, and `lost()` clearing the line and keeping the dots. It checks no colour. Skipped without PySide6 and its system libraries. |
| `tests/test_widgets_card_qml.py` | 35 tests. The Widgets card drawn offscreen from `desk` messages, with what it sends to agentd recorded: the AI card's shape (`glassLine`, `border`, `radiusLine`, 360 px), the sizes, weights and colours of its text and the 56, 24 and 22 px of its rows and parts, the part that is so `raised` with `fg` text and a part the widget cannot take `faint` and dead, nothing on it orange in any state, the fade and the height, a press asking once and the card following agentd's answer, `Reset the desk` and the `×`, what is too long cut short, and `shell/shell.qml` giving the card its column, its mask and the keyboard and putting the picture away while it is up. Also the Tips row: the card lists Tips last with its three parts and the desk's own words, each press is its own message, and with every row the desk lists the card still fits a small screen. Skipped without PySide6 and its system libraries. |
| `tests/test_connect_cards_qml.py` | The faces of the cards of connections drawn offscreen, with what they send to agentd recorded: the message, task and list faces chosen by the card's type, the thread and its scroll, the box and its keys, the ring and `Yours: Send` lit only while agentd says the draft is ready and the box holds exactly it, one press sending one message, the receipt and the sentence for a press that may have gone, the six marks of a list row and the colour of each, and that no `Text` of the faces is read as markup. The same file runs the bar's notification server against a stub of Quickshell's module. Skipped without PySide6 and its system libraries. |
| `tests/test_tips_card_qml.py`, `tests/test_tip_scene_qml.py` | The Tips card drawn offscreen (300 by 290, no accent, no dot, no timer and nothing running at rest, the arrows and the × fading with the pointer, a turn crossfading and instant under reduced motion) and the scenes' drawing (the 272 by 153 card with a 16 px stone in ink and a 32 px pill, text never below 12 px). [The Tips page](../architecture/tips.md#tests) has the rest. Skipped without PySide6 and its system libraries. |
| `tests/test_desk_drag_qml.py` | Among the desk's drag behaviour, what is drawn: the drop mark (300 by 3 px, in `fg`), the 0.55 dim of a card in hand and the 0.6 ghost chip. Skipped without PySide6 and its system libraries. |
| `tests/test_wallpaper.py` | 14 tests. The picture's pixels against the tokens, the dimming arithmetic, the shell file's layer, mask and path, and the config file. Five read the picture's pixels and need PySide6. Two redraw the picture with `scripts/make-wallpaper.py` and need Pillow, NumPy and CairoSVG. |
| `tests/test_boot_console.py` | 8 tests. The kernel parameters in the boot entry and the GRUB drop-in equal `scripts/console-palette.py`, greetd keeps Hyprland's start-up text off the console, and `background_color` is opaque `bg`. |
| `tests/test_appkit_kit.py` | `Theme.alpha`, among the kit's behaviour. |
| `tests/test_motion.py` | Reduced motion: the Theme's switch and its tokens, the shell's `Binding` and the runtime setting it from the variable, the stone's lean, `BusyIndicator`, `ProgressBar`, `Diagram`, and the desk's fold, strips, pill width, wash and ring, each with the switch on and off; and the guard that fails an animation in the shell, the kit or the built-in apps that ignores it, with the Tips scene's clock on its allowed list. Skipped without PySide6 and its system libraries. |

```sh
pytest -q tests/test_theme.py tests/test_brand.py tests/test_stone_qml.py tests/test_pill_qml.py tests/test_motion.py
pytest -q tests/test_wallpaper.py tests/test_boot_console.py
pytest -q tests/test_sessions_qml.py tests/test_desk_qml.py tests/test_connect_cards_qml.py
pytest -q tests/test_tips_card_qml.py tests/test_tip_scene_qml.py
BOMBADIL_SCREENS=/tmp/stones pytest -q tests/test_stone_qml.py    # also saves a picture of each face
bin/bombadil-app check tests/qml/style_gallery.qml --screenshot gallery.png
```

`BOMBADIL_SCREENS` saves a picture of `rest`, `working`, `listening`, `needs`, `stopped`, `resting` and `offline`, not of `starting` or `done`, and as `stone-ink-*.png` and `stone-small-*.png` the stone in ink (`rest`, `needs`) and at 16 px (`rest`, `needs`, `resting`, `offline`).

Apart from how `BusyIndicator` and the indeterminate `ProgressBar` move, with and without reduced motion, and the guard in `tests/test_motion.py` that reads every file of `Style/` for its animations, no pytest file asserts anything about a `Bombadil.Style` control. The style gallery is a visual check, run by hand: it draws most of the 41 controls in their states on `bg` and on `panel`, and reports `ok: true` when it loads without errors. It does not draw `Drawer`, `StackView`, `ScrollIndicator`, a plain `Popup` or `ApplicationWindow`, and `DialogButtonBox` only inside its `Dialog`.

## Known gaps

Each is read from the file named.

- The design note and the code differ on these points. The page documents the code; for the rows that are design intent, the note says what was meant:

  | The note says | The code has |
  |---|---|
  | A `hairline` token for borders and a `shadowPopup` token that popups, menus and tooltips get. | Neither token. Hairlines in `share/qml/Bombadil/Style/` are a literal `1` or the `Rectangle` default of 1 ([Shape and space](#shape-and-space) lists the other widths). `Style/Shadow.qml` builds the shadow; tooltips and drawers have none. |
  | Charts use `series-1` to `series-8`. | One array, `Theme.series`. |
  | `"Noto Sans Mono"` for commands and code. | `monoFamily` is the generic `monospace`; no code names a mono face. The image installs `noto-fonts` (`iso/packages.x86_64`). |
  | The focus ring is `focusRing`, 3 px outside the control. | `Theme.focusRing` is 2, and only the shell reads it (the cards of connections and the chips of a notice, 1 px off the control). `Style/FocusRing.qml` writes `2` and `-3` itself, and rows and tabs draw the ring inside. |
  | `title` (22/700) for a window's title row. | `share/qml/Bombadil/AppWindow.qml` draws it at `headingSize` (17), DemiBold. |
  | `display` is 34/700. | `displaySize` only, with no reader in the kit. |
  | 24 px icons in toolbars. | `Style/ToolButton.qml` sets 16. |
  | Never use `accent` for anything the machine is not doing. | A shown app chip's border, big and primary setup chips, primary notice chips, the button of a row on the Noticed card, the AI card's switch when on, and in the kit a primary button, a checked box or switch, the focus ring and text selection use it as a highlight. A session's dot uses `accent` while it works and `accentInk`, the accent's ink, when it is the person's turn. |
  | `info` (blue) is a coding session, and every dot follows it. | The desk's rows follow it (Needs you, Away, the Machine card's stack). The dots above the pill are `accent`, `accentInk`, `bad`, `borderActive` or `muted` by state and are never blue ([Session chips, dots and the peek](#session-chips-dots-and-the-peek)). |
  | Glass is `glassPill`, `glassLine`, `glassChip` and `glassCard`. | Six tokens: also `glassStrip` (95%) and `glassRaised` (`raised` at 94%). |
  | Every movement means one thing; nothing else moves. | The kit and the desk fade, slide, fold and spin: hover and press fades, popups, dialogs, `BusyIndicator`, the indeterminate `ProgressBar`, a card's fold and wash, the desk's 2000 ms ring ([Reduced motion](#reduced-motion)). A working session's dot pulses, which carries state. |

- Disabled controls use a literal `opacity: enabled ? 1 : 0.4` in 21 files of `share/qml/Bombadil/Style/`, and `shell/AiCard.qml` writes `opacity: usable ? 1 : 0.4` for a switch that cannot be flipped. `shell/CardButton.qml` dims a button that cannot be pressed to 0.5, and its label to 0.6.
- Reduced motion does not reach Hyprland's own window slides and fades (`animations` in `share/hypr/bombadil.lua`), and nothing in the repository sets `BOMBADIL_REDUCE_MOTION`, which `shell/shell.qml` and `src/bombadil/appkit/engine.py` read once, when they start ([Reduced motion](#reduced-motion)).
- Text smaller than the 12 px floor: `shell/NowCard.qml`, `shell/RowsCard.qml` and `share/qml/Bombadil/Diagram.qml` set 11 px.
- `faint` text that a person may need to read: `share/qml/Bombadil/Diagram.qml` draws a box's `note` and the `drawing…` label in it (2.8:1 on `panel`).
- The desk's text sizes (14, 13, 12, 11) are literals because `shell/DeskTheme.js` carries no type sizes (`shell/DeskCard.qml`, `shell/RowsCard.qml`).
- The pill's width on the desk's screen is a literal: `shell/DeskState.qml` computes `pillTarget` as 100 in the capsule, 360 while any window shares the stage, and `stageRoom`, `Math.max(360, Math.min(900, ...))`, when the stage is open, and `shell/shell.qml` repeats 360 as `Math.max(360, win.pillMax)` for the line, the found chips and the queued chips. A picture has its own width: `pictureTarget` is `Math.min(560, stageRoom)` while a window shares the stage and `pillTarget` otherwise, `pictureWidth` animates it in `pillAnimMs`, and `shell/shell.qml` reads it as `Math.max(360, win.pictureMax)`. The 560 and the 360 are literals, not tokens. A card of connections is no wider than a picture may be and at most 560 (a message, a task, the day or the card of words) or 480 (any other list), by `preferredWidth` in `shell/CardHost.qml`, which are literals as well. `pillMaxWidth` serves only the other screens and the setup and app chip rows, `DeskTheme.js` has no copy of it, and no test compares the two. `shell/AiCard.qml` is 360 wide by its own literal.
- Other numeric literals in the shell that repeat or stand in for a token value: the app chips in `shell/shell.qml` (height 28 is `chipHeight`; radius 14 is half that height and only coincides with `radiusLine`; a 15 px glyph is `lineSize`), `shell/QueueChips.qml` (15 px) and `shell/SetupChips.qml` (17 and 13 px, which are `headingSize` and `smallSize`). Some have no token: the 150 ms border fade of the app chips in `shell/shell.qml` and the 150 ms `pillAnimMs` in `shell/DeskState.qml`, which are neither `fast` nor `normal`, and the 500 ms `settleMs` there; the 24 px height of `shell/LineButton.qml`; the 30 px height of found chips and of setup chips that are not big (46 for the big pair), where `chipHeight` is 28; and the 36 by 20 switch of `shell/AiCard.qml`, a hand copy of `Style/Switch.qml`. The Tips card has its own: the 13 and 12 px text, the 28 px button with radius 14, the 272 px row and the 272 by 153 picture (`shell/TipsCard.qml`), and `share/qml/Bombadil/TipScene.qml` draws its mini pill, cards and keys at measures of its own (`cardM` and `appM`). The Widgets card has its own: the 360 px width, the 56 px rows, the 24 px control with 22 px parts and 10 px beside their words, and the 28 px of `Reset the desk` (`shell/WidgetsCard.qml`). The Noticed card has its own: the 300 px width (the value of `railWidth`), the 14 and 12 px round its body and the 22 px of a bare text button (`shell/NoticedCard.qml`, `shell/LineButton.qml`). The desk's drag adds more: the 3 px drop mark with radius 1.5 across a rail, and the 50 px grip, the title and the line under it, that starts a drag (`shell/DeskRail.qml`); the 0.55 opacity of `panel` over a card in hand (`shell/DeskRail.qml`) and of `strip` over a strip in hand (`shell/DeskStrips.qml`), which are not animated; and the 0.6 opacity of the ghost chip that shows what a card would fold into (`shell/DeskStrips.qml`). `shell/DeskDrag.qml` has none. The session chips add literals with no token: the dot's 10 px, its 16 px halo with a 2 px ring at 0.33 alpha, the sleeping dot's 0.7 opacity, the 600 ms pulse, the 120 px cap on a project's name, the 14 px inset of the chips row and the peek's 220 to 420 px (`shell/SessionChips.qml`, `shell/SessionPeek.qml`, `shell/shell.qml`). The cards of connections add literals with no token: the 1 px and 1.5 px outline of a box, its 0.7 read-only opacity, 28% selection wash, 220 px implicit width and 8 line limit (`shell/CardBox.qml`), the 2 px ring and the 0.5 and 0.6 dimming of a button (`shell/CardButton.qml`), the 12% and 50% of the warning block (`shell/DraftBar.qml`) and the `gapSmall + 2` dots (`shell/MessageFace.qml`, `shell/ListFace.qml`). No colour literal remains in `shell/*.qml`.
- The kit draws error and danger text in `bad` (4.1:1 on `panel`), not `badInk`: `share/qml/Bombadil/Style/Button.qml` (a `danger` button's ink), `share/qml/Bombadil/Style/MenuItem.qml` (a `danger` item), `share/qml/Bombadil/Field.qml` (a field's error text) and the `<title> could not load` heading in `src/bombadil/appkit/runtime.py`. It draws text in the other marks too: `share/qml/Bombadil/Badge.qml` and the delta of `share/qml/Bombadil/Stat.qml` take `Theme.tone(...)` (`good`, `warn`, `bad`, `info`), and the 11 px sub-text of a `Diagram` step is `warn` or `bad`. `accentInk`, `warnInk` and `badInk` have no reader under `share/qml`; `shell/StatusLine.qml` and `shell/shell.qml` read them, `shell/DevState.qml` and `shell/SessionChips.qml` read `accentInk`, `shell/DraftBar.qml` reads all three, the built-in mail app reads `badInk`, `warnInk` and `accentInk` (`share/apps/mail`), and the desk reads copies of `warnInk` and `badInk` as `DeskTheme.amberText` and `redText` (`shell/NowCard.qml`). The desk's Machine card draws the percent of a crossed line in `amber` or `red`, the marks (`shell/RowsCard.qml`; `bad` is 4.1:1 on the card).
- Hover and pressed shades are sometimes computed, not tokens: `Qt.lighter` and `Qt.darker` in `shell/RowsCard.qml`, `shell/AiCard.qml` and, under `share/qml/Bombadil/`, in `Style/Button.qml` (`danger`), `Style/Switch.qml`, `Style/SwitchDelegate.qml`, `Style/Slider.qml`, `Style/RangeSlider.qml`, `BarChart.qml` and `StackedBar.qml`. `shell/RowsCard.qml` also draws a `Do it` button in `accent` with `accentFg` text at 12 px, under the 14 px that `accentFg` needs; it is not reachable on `main`, because nothing sends a row with that button.
- The editor's syntax colours are not tokens: `PALETTE` in `src/bombadil/appkit/native/highlighter.py` repeats `accent`, `faint`, `fg` and `muted` as literals and adds six colours that no token holds. Changing `accent` does not change the editor, and no test compares them.
- `share/hypr/bombadil.lua` repeats `accent`, `border`, the radius and the gaps with no test against `Theme.qml`. Only `background_color` is checked.
- The stone is painted `good` for its first 400 ms whatever its face says (`settle` in `share/qml/Bombadil/Stone.qml`, skipped with `animate` off), a workaround for a colour change the scene graph dropped on a VM. The code gives no cause.
- The console palette holds six colours that no token names (`scripts/console-palette.py`).
- Six of the eight mail icons in `share/qml/Bombadil/icons/` are an earlier Lucide drawing than the 0.544.0 that `share/qml/Bombadil/icons/LICENSE` names for the folder ([Iconography](#iconography)).
- The design pages in `docs/design/pages` carry hand-copied OS values that have drifted from the tokens ([Light-page use](#light-page-use)).
- A JSON export of the tokens does not exist in the repository; `Theme.qml` is the only source.
